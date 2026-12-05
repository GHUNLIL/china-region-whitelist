#!/usr/bin/env bash
CN_ALLOW_CLOUDFLARE="${CN_ALLOW_CLOUDFLARE:-0}"

cn_validate_cloudflare() {
  [[ "${CN_ALLOW_CLOUDFLARE}" == 0 || "${CN_ALLOW_CLOUDFLARE}" == 1 ]] || { echo 'Cloudflare 开关须为 0/1。' >&2; return 1; }

}

cn_cloudflare_cidrs() {
  local version="$1" file="${DATA_DIR}/cloudflare/ipv${1}.txt"
  [[ "${CN_ALLOW_CLOUDFLARE}" == 1 ]] || return 0
  if [[ "${version}" == 6 ]]; then
    cn_read_ipv6_file "${file}"
  else
    [[ -s "${file}" ]] || { echo '缺少 Cloudflare IPv4 数据。' >&2; return 1; }
    local line result=""
    while IFS= read -r line || [[ -n "${line}" ]]; do
      [[ -n "${line}" && "${line}" != \#* ]] || continue
      cn_validate_ipv4_cidr "${line}" && [[ "${line}" != */0 ]] || return 1
      result+="${line}"$'\n'
    done < "${file}"
    [[ -n "${result}" ]] || return 1
    printf '%s' "${result}"
  fi
}

cn_render_nft_cloudflare() {
  [[ "${CN_ALLOW_CLOUDFLARE}" == 1 ]] || return 0
  local prefix="${1:-}"
  printf '    %sip saddr @cloudflare_v4 counter accept\n' "${prefix}"
  printf '    %sip6 saddr @cloudflare_v6 counter accept\n' "${prefix}"
}

cn_render_cloudflare_ipset() {
  [[ "${CN_ALLOW_CLOUDFLARE}" == 1 ]] || return 0
  local version="$1" family=inet cidrs="${cloudflare_cidrs}" cidr
  if [[ "${version}" == 6 ]]; then family=inet6; cidrs="${cloudflare_ipv6_cidrs}"; fi
  printf 'ipset create %s_cf%s hash:net family %s -exist\n' "${CN_SET_NAME}" "${version}" "${family}"
  printf 'ipset flush %s_cf%s\n' "${CN_SET_NAME}" "${version}"
  while IFS= read -r cidr; do
    [[ -z "${cidr}" ]] || printf 'ipset add %s_cf%s %s -exist\n' "${CN_SET_NAME}" "${version}" "${cidr}"
  done <<<"${cidrs}"
}

cn_render_iptables_cloudflare() {
  [[ "${CN_ALLOW_CLOUDFLARE}" == 1 ]] || return 0
  local version="$1" chain="$2" cmd=iptables
  [[ "${version}" == 4 ]] || cmd=ip6tables
  printf '%s -A %s -m set --match-set %s_cf%s src -j ACCEPT\n' "${cmd}" "${chain}" "${CN_SET_NAME}" "${version}"
}

cn_verify_data_manifest() {
  local data_dir="$1"
  # Do not permit checksum entries to escape the downloaded data directory.
  awk 'NF != 2 || $1 !~ /^[0-9a-f]+$/ || length($1)!=64 || $2 ~ /^\// || $2 ~ /(^|\/)\.\.(\/|$)/ {bad=1} END {exit bad}' "${data_dir}/SHA256SUMS" || return 1
  if command -v sha256sum >/dev/null 2>&1; then
    (cd "${data_dir}" && sha256sum --status -c SHA256SUMS)
  else
    (cd "${data_dir}" && shasum -a 256 -c SHA256SUMS >/dev/null)
  fi
}

cn_validate_download_freshness() {
  local candidate="$1" timestamp now previous file
  [[ -s "${candidate}/updated-at" ]] || { echo '数据包缺少生成时间。' >&2; return 1; }
  timestamp="$(cat "${candidate}/updated-at")"
  [[ "${timestamp}" =~ ^[0-9]{10}$ ]] || return 1
  now="$(date +%s)"
  if (( timestamp > now + 3600 || now - timestamp > 259200 )); then
    echo '数据包生成时间异常或已超过 72 小时，保留本机数据。' >&2
    return 1
  fi
  for file in "${DATA_DIR}/updated-at" "${CN_RUNTIME_DIR}/data/updated-at"; do
    [[ -s "${file}" ]] || continue
    previous="$(cat "${file}")"
    if [[ "${previous}" =~ ^[0-9]{10}$ ]] && (( timestamp < previous )); then
      echo '拒绝以较旧的数据包覆盖本机数据。' >&2
      return 1
    fi
  done
}
