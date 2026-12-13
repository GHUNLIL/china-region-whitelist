#!/usr/bin/env bash
# Sourced by firewall_lib.sh; country data remains local at runtime.
CN_ALLOWED_COUNTRIES="${CN_ALLOWED_COUNTRIES:-}"

cn_is_country_code() {
  [[ "$1" =~ ^[A-Za-z]{2}$ ]]
}

cn_normalize_country_code() {
  local code
  code="$(printf '%s' "$1" | tr '[:lower:]' '[:upper:]')"
  if ! cn_is_country_code "${code}" || ! awk -F '\t' -v code="${code}" '$1 == code {found=1} END {exit !found}' "${DATA_DIR}/countries.tsv"; then
    echo "未知国家/地区代码：$1（使用 CN、JP、US 等两位代码）" >&2
    return 1
  fi
  printf '%s\n' "${code}"
}

cn_normalize_countries() {
  local input="$1" code normalized result=""
  input="${input//,/ }"
  for code in ${input}; do
    normalized="$(cn_normalize_country_code "${code}")" || return 1
    case " ${result} " in *" ${normalized} "*) continue ;; esac
    result="${result:+${result} }${normalized}"
  done
  [[ -n "${result}" ]] || { echo '请至少选择一个国家/地区。' >&2; return 1; }
  printf '%s\n' "${result}"
}

cn_read_country_cidrs() {
  local code="$1" file
  if cn_is_all_china_selector "${code}"; then
    code=CN
    file="${CN_COUNTRY_FILE}"
  else
    code="$(cn_normalize_country_code "${code}")" || return 1
    file="${DATA_DIR}/country/${code}.txt"
  fi
  [[ -s "${file}" ]] || { echo "缺少国家级 ${code} CIDR 文件：${file}" >&2; return 1; }
  # Never let an empty, malformed, or default-route country list reach the firewall.
  awk '
    /^[[:space:]]*#/ || /^[[:space:]]*$/ {next}
    {sub(/[[:space:]]+$/, ""); n=split($0,p,"/"); m=split(p[1],a,".");
     if(n!=2 || m!=4 || p[2]!~/^[0-9]+$/ || p[2]<1 || p[2]>32) bad=1;
     for(i=1;i<=4;i++) if(a[i]!~/^[0-9]+$/ || a[i]>255) bad=1;
     lines[++count]=$0}
    END {if(bad || !count) exit 1; for(i=1;i<=count;i++) print lines[i]}
  ' "${file}" || { echo "国家级 ${code} IPv4 数据为空或格式错误。" >&2; return 1; }
}

cn_country_gate_cidrs() {
  [[ -n "${CN_ALLOWED_COUNTRIES}" ]] || return 0
  local countries code
  countries="$(cn_normalize_countries "${CN_ALLOWED_COUNTRIES}")" || return 1
  for code in ${countries}; do
    cn_read_country_cidrs "${code}" || return 1
  done
}

# IPv6 stays country-level: IPv4 province/ASN/port exceptions do not widen it.
cn_read_ipv6_file() {
  local file="$1"
  [[ -s "${file}" ]] || { echo "缺少 IPv6 数据：${file}" >&2; return 1; }
  awk '
    /^[[:space:]]*#/ || /^[[:space:]]*$/ {next}
    {sub(/[[:space:]]+$/, ""); n=split($0,p,"/"); a=p[1];
     if(n!=2 || p[2]!~/^[0-9]+$/ || p[2]<16 || p[2]>128 || a!~/^[23][0-9a-fA-F:]+$/) bad=1;
     compressed=index(a,"::"); rest=a; sub(/::/,"",rest);
     if(index(rest,"::") || index(a,":::") || (a ~ /:$/ && a !~ /::$/)) bad=1;
     count=split(a,parts,":"); groups=0;
     for(i=1;i<=count;i++) if(parts[i]!="") {groups++; if(length(parts[i])>4) bad=1}
     if((compressed && groups>=8) || (!compressed && groups!=8)) bad=1;
     lines[++total]=$0}
    END {if(bad || !total) exit 1; for(i=1;i<=total;i++) print lines[i]}
  ' "${file}" || { echo "IPv6 数据为空或格式错误。" >&2; return 1; }
}

cn_country_gate_ipv6_cidrs() {
  [[ -n "${CN_ALLOWED_COUNTRIES}" ]] || return 0
  local countries code file
  countries="$(cn_normalize_countries "${CN_ALLOWED_COUNTRIES}")" || return 1
  for code in ${countries}; do
    file="${DATA_DIR}/country6/${code}.txt"
    if [[ ! -e "${file}" ]] && [[ -s "${DATA_DIR}/countries6.tsv" ]] && ! awk -F '\t' -v code="${code}" '$1 == code {found=1} END {exit !found}' "${DATA_DIR}/countries6.tsv"; then
      continue # Explicitly no allocation in this family; never wildcard allow.
    fi
    cn_read_ipv6_file "${file}" || return 1
  done
}

cn_render_nft_country_gate() {
  local prefix="${1:-}"
  cn_render_nft_cloudflare "${prefix}"
  [[ -n "${CN_ALLOWED_COUNTRIES}" ]] || return 0
  if [[ -z "${prefix}" ]]; then
    # Preserve neighbor discovery and error reporting independently of country.
    printf '    meta nfproto ipv6 meta l4proto ipv6-icmp icmpv6 type { 1, 2, 3, 4 } accept\n'
    printf '    meta nfproto ipv6 ip6 hoplimit 255 meta l4proto ipv6-icmp icmpv6 type { 133, 134, 135, 136 } accept\n'
  fi
  if [[ -n "${country_ipv6_cidrs:-}" ]]; then
    printf '    %sip6 saddr @country_allowed_v6 counter accept\n' "${prefix}"
  fi
  printf '    %smeta nfproto ipv6 reject\n' "${prefix}"
  if [[ "${asn_gate_enabled:-0}" == 1 ]]; then
    local path=input
    [[ -z "$prefix" ]] || path=forward
    printf '    %smeta nfproto ipv4 jump asn_%s\n' "$prefix" "$path"
  else
    printf '    %sip saddr != @country_allowed_v4 reject\n' "$prefix"
  fi
}

cn_render_clear_country_ipv6() {
  local entry
  printf 'if command -v ip6tables >/dev/null 2>&1; then\n'
  for entry in INPUT FORWARD; do
    printf "ip6tables -S %s | awk '\$0 ~ / -j CN_COUNTRY_V6( |\$)/ { sub(/^-A /, \"-D \"); print \"ip6tables \" \$0 }' | sh\n" "${entry}"
  done
  printf 'ip6tables -F CN_COUNTRY_V6 2>/dev/null || true\n'
  printf 'ip6tables -X CN_COUNTRY_V6 2>/dev/null || true\n'
  printf 'fi\n'
  printf 'command -v ipset >/dev/null 2>&1 && ipset destroy %s_country6 2>/dev/null || true\n' "${CN_SET_NAME}"
}

cn_render_country_ipv6_guard() {
  local mode="$1" ifaces="$2" iface kind
  cn_render_clear_country_ipv6
  [[ -n "${CN_ALLOWED_COUNTRIES}" || "${CN_ALLOW_CLOUDFLARE}" == 1 ]] || return 0
  if [[ -n "${country_ipv6_cidrs:-}" ]]; then
    printf 'ipset create %s_country6 hash:net family inet6 -exist\n' "${CN_SET_NAME}"
    printf 'ipset flush %s_country6\n' "${CN_SET_NAME}"
    local cidr
    while IFS= read -r cidr; do
      [[ -z "${cidr}" ]] || printf 'ipset add %s_country6 %s -exist\n' "${CN_SET_NAME}" "${cidr}"
    done <<<"${country_ipv6_cidrs}"
  fi
  cn_render_cloudflare_ipset 6
  printf 'ip6tables -N CN_COUNTRY_V6\n'
  printf 'ip6tables -A CN_COUNTRY_V6 -i lo -j ACCEPT\n'
  printf 'ip6tables -A CN_COUNTRY_V6 -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT\n'
  for kind in 1 2 3 4; do
    printf 'ip6tables -A CN_COUNTRY_V6 -p ipv6-icmp --icmpv6-type %s -j ACCEPT\n' "${kind}"
  done
  for kind in 133 134 135 136; do
    printf 'ip6tables -A CN_COUNTRY_V6 -p ipv6-icmp --icmpv6-type %s -m hl --hl-eq 255 -j ACCEPT\n' "${kind}"
  done
  cn_render_iptables_cloudflare 6 CN_COUNTRY_V6
  if [[ -n "${country_ipv6_cidrs:-}" ]]; then
    printf 'ip6tables -A CN_COUNTRY_V6 -m set --match-set %s_country6 src -j ACCEPT\n' "${CN_SET_NAME}"
  fi
  if [[ -n "${CN_ALLOWED_COUNTRIES}" ]]; then
    printf 'ip6tables -A CN_COUNTRY_V6 -j REJECT\n'
  else
    printf 'ip6tables -A CN_COUNTRY_V6 -j RETURN\n'
  fi
  printf 'ip6tables -I INPUT 1 -j CN_COUNTRY_V6\n'
  if [[ "${mode}" == "all" ]]; then
    printf 'ip6tables -I FORWARD 1 -m conntrack --ctstate DNAT -j CN_COUNTRY_V6\n'
  elif [[ "${mode}" == "selected" ]]; then
    for iface in ${ifaces}; do
      printf 'ip6tables -I FORWARD 1 -i %s -m conntrack --ctstate DNAT -j CN_COUNTRY_V6\n' "${iface}"
      printf 'ip6tables -I FORWARD 1 -o %s -m conntrack --ctstate DNAT -j CN_COUNTRY_V6\n' "${iface}"
    done
  fi
}

# An ASN match skips only the country check. RETURN resumes the existing
# IP/port policy; ACCEPT here would bypass explicit denies and port restrictions.
cn_asn_gate_port() {
  local spec="$1" set_name="$2" proto port
  for proto in tcp udp; do
    if [[ "$gate_backend" == nft ]]; then
      if [[ "$gate_path" == input ]]; then
        printf '    %s dport %s ip saddr @%s return\n' "$proto" "$spec" "$set_name"
      else
        printf '    meta l4proto %s ct original proto-dst %s ip saddr @%s return\n' "$proto" "$spec" "$set_name"
      fi
    else
      port="$(cn_iptables_port_spec "$spec")"
      printf 'iptables -A CN_ASN_GATE -p %s -m conntrack --ctstate DNAT --ctorigdstport %s -m set --match-set %s src -j RETURN\n' "$proto" "$port" "$set_name"
      printf 'iptables -A CN_ASN_GATE -p %s -m conntrack ! --ctstate DNAT --dport %s -m set --match-set %s src -j RETURN\n' "$proto" "$port" "$set_name"
    fi
  done
}

cn_asn_gate_policy() {
  local index="$1" port="$2" selectors="$3" numbers
  numbers="$(cn_list_asns_from_port_policies "$port=$selectors")" || return 1
  [[ -n "$numbers" ]] || return 0
  cn_asn_gate_set "pa$index" "$numbers" "$port"
}

cn_asn_gate_exception() {
  local index="$1" port="$2" rules="$3" numbers set_name
  numbers="$(cn_collect_port_exception_values "$rules" allow asn)" || return 1
  [[ -n "$numbers" ]] || return 0
  if [[ "$gate_backend" == nft ]]; then
    set_name="$(cn_nft_port_exception_set_name "$index" allow asn)"
  else
    set_name="$(cn_port_exception_set_name "$index" allow asn)"
  fi
  cn_asn_gate_port "$port" "$set_name"
}

# Never reuse a mixed IP/region/ASN set as a country exception.
cn_asn_gate_set() {
  local suffix="$1" numbers="$2" port="${3:-}" ranges name
  name="${CN_SET_NAME}_$suffix"
  if [[ "$gate_path" == sets ]]; then
    ranges="$(cn_collect_asn_cidrs ${numbers})" || return 1
    [[ -n "$ranges" ]] || { echo 'ASN 白名单没有可用前缀。' >&2; return 1; }
    if [[ "$gate_backend" == nft ]]; then
      ranges="$(cn_normalize_ipv4_cidrs_for_nft <<<"$ranges")" || return 1
      cn_render_nft_ip_set_definition "$name" "$ranges" "  "
    else
      cn_render_iptables_set_from_cidrs "$name" "$ranges"
    fi
  elif [[ -n "$port" ]]; then
    cn_asn_gate_port "$port" "$name"
  elif [[ "$gate_backend" == nft ]]; then
    printf '    ip saddr @%s return\n' "$name"
  else
    printf 'iptables -A CN_ASN_GATE -m set --match-set %s src -j RETURN\n' "$name"
  fi
}

cn_render_asn_gate() {
  local gate_backend="$1" numbers="$2" policies="$3" gate_path=sets
  [[ -n "$CN_ALLOWED_COUNTRIES" ]] || return 0
  [[ -n "$numbers" || "$policies $CN_PORT_EXCEPTIONS" =~ [Aa][Ss][0-9] ]] || return 0
  asn_gate_enabled=1
  if [[ -n "$numbers" ]]; then cn_asn_gate_set asn "$numbers" || return 1; fi
  cn_for_each_port_policy "$policies" cn_asn_gate_policy || return 1
  for gate_path in input forward; do
    if [[ "$gate_backend" == nft ]]; then
      printf '  chain asn_%s {\n' "$gate_path"
    else
      printf 'iptables -N CN_ASN_GATE 2>/dev/null || true\niptables -F CN_ASN_GATE\n'
    fi
    if [[ -n "$numbers" ]]; then cn_asn_gate_set asn "$numbers"; fi
    cn_for_each_port_exception "$CN_PORT_EXCEPTIONS" cn_asn_gate_exception || return 1
    cn_for_each_port_policy "$policies" cn_asn_gate_policy || return 1
    if [[ "$gate_backend" == nft ]]; then
      printf '    ip saddr != @country_allowed_v4 reject\n  }\n'
    else
      printf 'iptables -A CN_ASN_GATE -m set ! --match-set %s_country src -j REJECT\n' "$CN_SET_NAME"
      break
    fi
  done
}
