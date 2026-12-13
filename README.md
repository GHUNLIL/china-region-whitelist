# 中国大陆 IP 白名单一键脚本

这个项目用于在普通中国大陆服务器上按国家/省级 IP 段限制入站访问：只有交互选择的中国大陆 `CN`、省/自治区/直辖市、三大运营商公众接入网（近似普通家宽）、当前 SSH 客户端 IP，以及可选的 ASN/IP 白名单可以访问服务器，其他来源访问入站端口会被拒绝。脚本支持全局单 IP 允许/屏蔽、端口白名单和最高优先级的“单端口+单 IP/ASN”允许/屏蔽。所有端口规则同时限制本机 `INPUT` 的 TCP/UDP，以及 DNAT `FORWARD` 原始目标端口的 TCP/UDP；不会出现只限制 TCP、遗漏 UDP 的情况。

脚本不管理 `OUTPUT` 出站流量，服务器向外连接不受限制；默认只托管本机 `INPUT` 和 DNAT/端口转发类入站 `FORWARD` 流量，因此本机服务和 flvx 这类 nftables 端口转发会走同一套整机白名单。

仓库通过 GitHub Actions 每小时计划同步上游 CIDR 数据，将 IPv4/IPv6 国家库、Cloudflare AS13335 双栈库、省级 CIDR、家宽及内置 ASN 文件一起打包。`data/metadata.json` 记录最近成功同步时间和来源，`data/SHA256SUMS` 校验完整数据包。服务器端不需要安装 Python，也不新增自动更新定时器。GitHub 调度可能延迟，上游 ASN 数据通常每日更新，不能保证秒级实时或绝对准确的物理定位。

默认入口面向中国大陆服务器：一行 `bash <(curl ...)` 会在打开配置菜单前，通过 GitHub 代理一次性下载并校验完整项目。进入菜单后，地区、家宽以及 DMIT、AWS、DDPS、HiNet、Nearoute、So-net、SoftBank 等内置 ASN 都只读本地文件，不会在选择或应用阶段临时联网。

## 项目结构

- `bootstrap.sh`：默认的一键拉取入口，会下载完整项目并执行 `install.sh`
- `install.sh`：服务器上运行的一键脚本
- `tools/ui_lib.sh`：键盘菜单、输入、返回/取消和多选状态回显
- `data/regions.json`：省份索引
- `data/regions.tsv`：服务器 Bash 运行时读取的省份索引
- `data/countries.tsv`：离线国家/地区代码索引
- `data/country/*.txt`：各国家/地区的 IPv4 段
- `data/country6/*.txt`、`data/countries6.tsv`：IPv6 国家库和索引
- `data/cloudflare/ipv4.txt`、`data/cloudflare/ipv6.txt`：AS13335 双栈前缀
- `tools/cloudflare_lib.sh`：Cloudflare 全端口例外和数据校验
- `data/metadata.json`、`data/updated-at`、`data/SHA256SUMS`：成功同步时间、数据来源及完整性校验
- `tools/country_lib.sh`：国家限制和 IPv6 防绕过规则
- `tools/prepare_country_data.py`：生成离线国家数据
- `data/country/CN.txt`：APNIC 国家级中国大陆 IPv4 段，用于“全国/CN”
- `data/regions/*.txt`：本地省级 CIDR 段
- `data/asn/presets.tsv`：交互菜单内置的常用 ASN 快捷选项
- `data/asn/*.txt`：预制 ASN IPv4 段，例如 `AS906`、`AS16509`
- `data/carriers/home-broadband-asns.tsv`：保守筛选的电信、联通、移动公众接入网 ASN 清单
- `data/carriers/home-broadband.txt`：由上述 ASN 生成的离线 IPv4 前缀包
- `tools/region_tool.py`：开发/测试用的本地数据解析工具
- `tools/firewall_lib.sh`：防火墙辅助函数
- `tools/prepare_home_broadband_data.sh`：刷新三大运营商公众接入网前缀包
- `tools/cidr_merge.py`：合并/排除 CIDR 列表并做覆盖量检查（仅数据生成时使用）
- `tests/fixtures/asn/`：测试用 ASN 前缀夹具
- `tests/`：不触碰真实防火墙的本地测试

## 使用

推荐在大陆服务器上直接运行：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh)
```

多选菜单按 N、P 翻页，空格选择，回车把选择带回编辑器。正式部署需选择「完成配置并进入应用确认」，并在验证新连接后确认保存。

`dry-run` 仅预览，不保存也不应用。交互终端显示摘要，重定向标准输出到文件可保留完整规则。

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) dry-run
```

确认无误后正式运行：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply
```

正式应用后，脚本会先临时加载规则并等待 60 秒确认。请用新窗口测试 SSH/业务端口，确认可访问后输入 `YES`、`yes` 或 `y`，脚本才会保存配置并启用开机恢复；如果超时或未确认，会自动清理本次规则。可用 `CN_POST_APPLY_TIMEOUT=120` 调整等待时间，或用 `CN_POST_APPLY_CONFIRM=0` 关闭这个保护。

`bootstrap.sh` 会把项目安装或更新到 `/opt/china-region-whitelist`，逐项确认所有内置 ASN 文件齐全，然后用 root 权限执行真正的 `install.sh`。如果当前不是 root，会自动调用 `sudo`。下载默认先走 `gh-proxy.com`，失败后自动尝试直连，并带连接/总时长限制，不再无限等待。

如需手动方式，也可以克隆仓库后运行：

```bash
git clone https://github.com/GHUNLIL/china-region-whitelist.git
cd china-region-whitelist
sudo bash install.sh apply
```

直接运行已经安装的 `/opt/china-region-whitelist/install.sh apply` 时，脚本也会默认在进入菜单前尝试拉取一次完整预制数据包；同步失败则回退到校验通过的随包数据。`--offline` 模式只会在运行时数据完整且比随包数据更新时才优先使用它，避免旧缓存覆盖新安装包。若明确不希望联网，可加 `--offline`。

脚本默认进入分组后的键盘配置主界面。上/下键移动，空格勾选或取消，回车保存；多选页可以按 `A` 全选、`C` 清空、`Esc` 或 `Q` 取消。菜单上下移动支持首尾循环。

主界面提供国家访问限制、Cloudflare AS13335 全端口放行，以及以下入口：

1. 编辑默认白名单：勾选 `全国（中国大陆 CN）`、`三大运营商公众接入网（近似普通家宽）`，或具体省/自治区/直辖市。
2. 编辑 ASN 白名单：多选 DMIT、AWS、DDPS、HiNet、Nearoute、So-net、SoftBank 等内置项，并可加入自定义 ASN。
3. 编辑入站托管范围：选择仅本机服务、所有 DNAT 入站转发，或指定网络接口的 DNAT 转发。
4. 管理端口白名单：在子菜单中新增、修改、确认删除或手动编辑完整策略。
5. 管理高级允许/屏蔽规则：配置全局单 IP 和最高优先级的端口 IP/ASN 例外。
6. 查看当前完整配置和规则优先级。
7. 维护工具：重新载入已保存配置、同步预制数据，或在正式应用模式下清理规则。
8. 完成配置并预览/进入应用确认。

如果 `/etc/china-region-whitelist.conf` 已存在，脚本会把已保存的省份、ASN、端口规则、IP 例外和转发接口载入草案。再次进入编辑页时原有选项会自动勾选；直接返回或取消不会清空旧配置。端口策略修改会带入旧端口和选择，直接回车保留当前值，输入 `-` 才会明确清空可选字段。

启用国家访问限制时，IPv4 和 IPv6 均使用所选国家库；IPv6 国家库覆盖 232 个有分配数据的国家/地区，IPv4 覆盖 238 个。IPv6 按国家粒度放行，不套用仅适用于 IPv4 的省份、普通 ASN 或端口 IP 策略。没有 IPv6 分配记录的国家不产生 IPv6 允许项；索引中应存在但文件缺失或损坏时，应用失败。

IPv6 数据位于 `data/country6/`，来源为 IPdeny 的 RIR 分配列表，中国大陆额外合并 APNIC 的 CN IPv6 分配。数据库表示分配归属，不保证地址物理位置。其他独立防火墙表仍可能拒绝访问，本项目不会覆盖它们。

## Cloudflare AS13335 全端口放行

在主菜单选择“Cloudflare AS13335 全端口放行（IPv4/IPv6）”，可启用或关闭。默认关闭，已有配置缺少该字段时也按关闭处理。

- 开启：`AS13335` 的 IPv4/IPv6 来源在本脚本托管范围内直接允许，覆盖全部端口和协议，包括 TCP/UDP、本机 INPUT 和选定范围的 DNAT FORWARD。
- 优先级：已建立连接/回环保护之后，国家限制、端口限制、单 IP/ASN 拒绝规则之前。这是用户显式开启的例外，因此即使设置“仅允许 CN”，Cloudflare 来源仍可访问。
- 关闭：移除特殊放行，恢复普通规则判断；不等于额外拉黑 Cloudflare。没有启用国家限制时，IPv6 仍保持原有未托管语义。
- 配置保存为 `CN_ALLOW_CLOUDFLARE=1` 或 `0`，开机离线恢复。数据从 `ipverse/as-ip-blocks` 的 AS13335 双栈前缀同步，随仓库更新；不是仅放行 CDN 官网公布的回源网段，也不包含 Cloudflare 其他 ASN。

```bash
# 预览“仅允许 CN + Cloudflare AS13335 全端口例外”
bash install.sh dry-run --offline --block-foreign --allow-cloudflare
# 交互编辑现有配置，并明确启用 Cloudflare
sudo bash install.sh apply --allow-cloudflare
# 交互编辑现有配置，并关闭 Cloudflare 特殊放行
sudo bash install.sh apply --no-cloudflare
```

CF 代理网站的源站看到的是 Cloudflare 来源；如果还需要按真实访客国家限制，应在 Cloudflare 或网站层配置。

显式允许的 IPv4 ASN 优先于国家限制。全局 ASN 在所有受管端口跳过国家检查，端口白名单中的 ASN 和端口 ASN 允许例外只在指定 TCP/UDP 端口跳过该检查。DNAT 按转发前的原始端口判断。其他来源仍须通过国家检查。通过检查后继续按下列优先级判断，显式 Cloudflare 全端口例外保持不变。

1. 单端口+单 IP 允许/屏蔽；同一单 IP 不允许同时配置相反动作。
2. 单端口+ASN 允许/屏蔽；若同一来源同时命中端口 IP 与端口 ASN，以更具体的单 IP 为准。
3. 端口白名单；命中端口策略后必须匹配该端口自己的白名单，否则拒绝。
4. 全局单 IP 允许/屏蔽。
5. 全局地区、家宽和 ASN 白名单。
6. 未命中则拒绝。

同一优先级若不同 ASN 前缀重叠，屏蔽先于允许。已经建立的连接仍由 `ESTABLISHED,RELATED` 保护；新连接按上述优先级判断。

`全国` / `中国` / `CN` 会使用国家级 `data/country/CN.txt`，不会再展开成所有省份 CIDR；只有选择具体省份时才读取省级 CIDR 文件。

## 一键屏蔽国外 / 仅允许指定国家访问

在主菜单选择“国家访问限制”，可一键仅允许中国大陆 `CN`，也可多选国家/地区。快捷命令跳过配置菜单，仍保留应用前确认和应用后的连接确认：

```bash
# 预览仅允许中国大陆的规则
bash install.sh dry-run --offline --block-foreign

# 仅允许中国大陆
sudo bash install.sh apply --offline --block-foreign

# 仅允许中国大陆、日本、新加坡（国家之间为并集）
sudo bash install.sh apply --offline --allow-countries=CN,JP,SG
```

也可直接通过一键入口应用：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply --block-foreign
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply --allow-countries=CN,JP,SG
```

- 使用两位国家/地区代码，不区分大小写，支持逗号分隔；完整列表在 `data/countries.tsv`。本次随包提供 238 个有 IPv4 分配数据的国家/地区。
- 升级提示：启用国家限制且已有 ASN 白名单时，指定 ASN 的境外 IPv4 前缀也会获得相应范围的国家豁免。若要求严格限制国家，请移除相关 ASN 允许项并关闭 Cloudflare 例外。端口限制和拒绝规则仍按原有顺序执行。
- 与原脚本一样，默认覆盖本机 `INPUT` 和 DNAT 入站 `FORWARD`，包括 TCP/UDP；不管理 `OUTPUT`、普通路由转发，也不终止已建立连接。接口限定仍生效。
- **IPv4 和 IPv6 均按所选国家库放行**，未匹配的新连接拒绝；保留回环、已建立连接和必要 ICMPv6 控制报文。iptables 后端需要 `ip6tables`，缺少时会尝试安装依赖。
- SSH 临时 IP 也不能绕过国家限制。如果管理 IP 不在所选国家范围内，新 SSH 连接会被拒绝；务必通过新连接确认后再保存。超时清理和 `clear` 会一并移除 IPv6 防护规则。
- 快捷命令建立新的国家配置草案，不载入旧的 ASN/端口/IP 例外；交互菜单选择国家限制会替换默认地区选择，并保留草案中的其他例外。要保留并编辑已有规则，请使用交互菜单。
- 配置保存为 `CN_ALLOWED_COUNTRIES`，重启时离线恢复；旧配置缺少此字段时不启用额外国家限制。关闭国家限制后，普通地区/ASN 白名单仍然生效。

国家数据也可以用于普通白名单和端口白名单，例如 `22=CN,JP;443=US,AS45090`。只有启用“国家访问限制”时才增加上述强制限制和 IPv6 防护。

`CN` 保留原有多个中国大陆路由源的并集；其他国家/地区由 [IPdeny](https://www.ipdeny.com/ipblocks/) 的 IPv4 分配列表生成，国家代码表示地址分配归属，不保证实际物理位置。`HK`、`MO`、`TW` 为独立数据项，不会因为选择 `CN` 而自动并入。上游数据有延迟或误差，无法保证识别代理/VPN 的真实使用者所在地。

所有国家文件随包下载，选择和恢复规则时无需额外联网。GitHub Actions 每小时更新；生成阶段会拒绝畸形前缀、国家丢失和单国覆盖量下降超过 5% 的更新。手动刷新：

```bash
python3 tools/prepare_country_data.py
# 核实上游确实缩减后才使用 --allow-shrink
```

## 数据准确性说明

- 省级 CIDR 是 IP 地理定位结果，不是运营商登记信息。手机 4G/5G、部分家宽出口经常被定位到其他省份或只定位到“中国”，约 7% 的国内地址不属于任何省份文件。如果只勾选了具体省份，异地用户或移动网络用户很可能连不上；需要稳定访问时建议改选 `全国（中国大陆 CN）`，或额外勾选“三大运营商公众接入网”。
- 定时更新会做覆盖量检查：若新数据覆盖的地址数比仓库现有数据骤降（双栈国家、Cloudflare、ASN、家宽低于 95%，单个省份低于 70%），更新任务会失败并保留旧数据，避免上游临时出错导致误封。确认上游确实缩减时，可用 `python tools/prepare_data.py --refresh-index --force --allow-shrink` 或 `CN_ALLOW_SHRINK=1 bash tools/prepare_home_broadband_data.sh` 强制更新。
- 已安装的服务器不会自动拿到新数据；仓库保持每小时定时同步，服务器按需运行 `update-data`（见下文）再恢复/应用规则。下载失败、校验失败或过期/回退的数据不会替换已有运行时数据。`metadata.json` 的时间仅表示成功抓取并验证的时间，不代表上游实时定位。

## 常用 ASN 快捷选项

“编辑全局 ASN 白名单”内置以下可多选项，同时保留手动输入：

| 网络 | ASN | 登记名称 |
| --- | --- | --- |
| DMIT | `AS906` | DMIT Cloud Services |
| AWS | `AS16509` | Amazon.com, Inc. |
| DDPS | `AS18526` | DDPS Networks, LLC |
| HiNet | `AS3462` | Chunghwa Telecom Co., Ltd. |
| Nearoute | `AS51847` | Nearoute Limited |
| So-net | `AS2527` | Sony Network Communications Inc. |
| SoftBank | `AS17676` | SoftBank Corp. |
| 腾讯云 | `AS45090` | Shenzhen Tencent Computer Systems Company Limited |
| 腾讯云国际 | `AS132203` | Shenzhen Tencent Computer Systems Company Limited |
| 火山引擎 | `AS137718` | Beijing Volcano Engine Technology Co. Ltd. |
| Wave（Blossom 示例网络） | `AS11404` | Wave Broadband |
| HE / Tunnel Broker（IPv4） | `AS6939` | Hurricane Electric LLC |

Wave 预设按示例 IP `208.76.154.155` 核实：RIPEstat 返回宣告网络 `AS11404`、路由 `208.76.152.0/22`，随包 AS11404 数据覆盖该 IP。这里允许整个 Wave ASN，不能据此识别所有 Blossom 产品。

HE 预设包含 **AS6939 宣告的 IPv4 前缀**，范围大于 Tunnel Broker 服务端。它不代表 HE 的全部下游网络，也不会放行 `2001:470::/32` 等 IPv6 隧道用户地址。普通 ASN 预设仍只处理 IPv4；IPv6 国家限制使用国家库，Cloudflare 专用开关额外支持 AS13335 双栈。若业务依赖 HE IPv6，需要确保该来源在已选国家库或其他明确配置中。

这些是常用主 ASN 快捷项，不代表相应品牌旗下的全部网络。目标 IP 如果由其他 ASN 宣告，仍需在“手动输入其他 ASN”中补充。内置项及其 IPv4 前缀由 `data/asn/presets.tsv` 和 GitHub Actions 定时更新；启动校验会要求表中的每个 ASN 都存在对应前缀文件，避免选完后才临时联网。

## 三大运营商普通家宽模式

在全局白名单或端口白名单中选择 `三大运营商公众接入网（近似普通家宽）`，手动格式可写 `HOME`、`家庭宽带` 或 `普通家宽`。该模式使用 `data/carriers/home-broadband-asns.tsv` 中保守筛选的电信、联通、移动公众接入网 ASN，并明确不包含独立的 IDC、云、IoT、5G-only、工业互联网和国际精品网 ASN；例如不包含电信 CN2 `AS4809`、联通 CUII `AS9929` 和移动国际 `AS58453`。

前缀包由两部分合并：上述 ASN 清单的宣告前缀，加上 `gaoyifan/china-operator-ip` 按运营商整理的 `chinanet`、`unicom`、`cmcc` 列表（覆盖清单未逐个列出的省级 ASN）。合并时会去掉 `AS4809`、`AS9929`、`AS58453` 宣告的前缀，但不会删除 ASN 清单本身已包含的地址。

重要限制：ASN 只能判断 IP 前缀由哪个自治系统宣告，无法证明某个具体 IP 一定是住宅用户。同一个公众接入 ASN 仍可能混有政企或机房地址。若必须做到商业数据库级别的“住宅代理/机房 IP”识别，需要另接带 usage-type 的实时 IP 情报源；本项目当前提供的是可审计、可离线运行的 ASN 级近似。

端口策略也支持高级手动输入完整格式：

```text
22=上海市,AS16509,1.2.3.4/32;10000-20000=广东省,江苏省
```

白名单项可写：

- `全国` / `中国` / `CN`
- `HOME` / `家庭宽带` / `普通家宽`
- 省份或直辖市，例如 `上海市`、`广东省`
- ASN，例如 `AS16509`
- IPv4 或 IPv4 CIDR，例如 `1.2.3.4`、`1.2.3.0/24`

全局单 IP 规则只接受单个 IPv4，不接受 CIDR：

交互界面会先让你选择“允许一个 IP”或“屏蔽一个 IP”，然后再输入 IP 地址；可以连续添加多条规则，最后选择“完成”。底层保存为明确的动作格式：

```text
allow:1.2.3.4,deny:5.6.7.8
```

手动输入完整规则时，也可简写为 `+1.2.3.4,-5.6.7.8`。

端口 IP/ASN 例外只接受单端口，以及单个 IPv4 或 ASN：

```text
22=allow:1.2.3.4,deny:AS4809;443=allow:AS4134,deny:5.6.7.8
```

每个端口只写一次，并把该端口的所有例外合并在同一条中。这些规则同时生成 TCP、UDP 规则；对 DNAT/端口转发会匹配连接的原始目标端口。

如果当前环境没有可用 TTY，脚本会自动退回兼容的文本输入模式。也可以设置 `CN_VISUAL_MENU=0` 关闭键盘菜单。

默认整机托管本机服务和 DNAT/端口转发类入站 `FORWARD` 流量，不托管 `OUTPUT`，也不会拦截普通出站转发。如果你的转发都由 [Sagit-chu/flvx](https://github.com/Sagit-chu/flvx) 的 nftables 模式管理，flvx 转发端口会自动受同一白名单保护。本脚本在 nft 后端下只创建 `table inet china_region_whitelist`，不会删除或重写 flvx 使用的 `table inet flvx`。

nftables 本身没有“国家等于 CN”的内置匹配，国家/省份/ASN 白名单最终都需要转换成 IPv4 CIDR set。nft 后端会用单次 `nft -f` 批量加载整张表，并在写入前去掉已被大网段覆盖的小网段，避免逐条 `nft add element` 造成的慢速导入和 interval overlap。nft 表替换使用单个原子事务，规则校验失败时保留旧表。

键盘界面可以直接编辑入站托管范围。无 TTY 文本模式下，如果只想限制本机服务、不托管 DNAT 入站转发，可以设置 `CN_FORWARD_MODE_DEFAULT=none`；如果只想托管指定接口上的 DNAT 入站转发，可以设置 `CN_FORWARD_MODE_DEFAULT=selected CN_FORWARD_IFACES_DEFAULT="tun0 wg0"`。

`apply` 成功后会保存选择到 `/etc/china-region-whitelist.conf`，并安装 `china-region-whitelist.service`。服务器重启后，systemd 会自动按保存的省份、ASN 和端口策略恢复规则；恢复时默认使用随包数据和本地 ASN 缓存，不依赖网络或 Python。

防火墙后端默认 `CN_FIREWALL_BACKEND=auto`：检测到 `nft` 时优先使用 nftables，否则回落到 iptables/ipset。也可以显式指定：

```bash
CN_FIREWALL_BACKEND=nft bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply
CN_FIREWALL_BACKEND=iptables bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply
```

默认随包数据已经由仓库定时同步。若需要在服务器上更新到 GitHub 仓库里的最新预制数据，可以运行下面命令；这一步只需要 `curl` 和 `tar`，不需要 Python：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) update-data
```

明确使用仓库内置数据：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply --offline
```

查看状态：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) status
```

清除规则：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) clear
```

如果已经无法正常联网拉取脚本，请从云厂商控制台或仍未断开的 SSH 窗口直接执行：

```bash
systemctl disable --now china-region-whitelist.service 2>/dev/null || true
rm -f /etc/systemd/system/china-region-whitelist.service /etc/china-region-whitelist.conf
systemctl daemon-reload 2>/dev/null || true
nft delete table inet china_region_whitelist 2>/dev/null || true
```

重新同步已保存的 ASN 前缀并恢复规则：

```bash
bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) update-asn
```

## 本地验证

```bash
python3 -m unittest discover -s tests -v
bash -n install.sh bootstrap.sh tools/*.sh
# Linux 上使用全新网络命名空间验证实际规则，绝不在主机网络中执行测试
sudo unshare --net bash tests/test_firewall_netns.sh
```

## 安全提示

`apply` 会拒绝所有未命中白名单的入站流量，包括 SSH。脚本会检测当前 SSH 客户端 IP，并询问是否加入本次白名单，建议保留默认 `Y`。

国家级 `CN` IPv4 数据取 APNIC delegated stats、`misakaio/chnroutes2`（BGP 路由表）、`gaoyifan/china-operator-ip` 和 `metowolf/iplist` 国家列表的并集，避免只看 APNIC 登记信息时漏掉在其他 RIR 登记、但由国内网络实际宣告使用的地址段；省级 CIDR 数据来自 `metowolf/iplist`，家宽 ASN 登记和用户规模参考 APNIC/APNIC Labs，ASN 前缀来自 `ipverse/as-ip-blocks`。这些数据由 GitHub Actions 生成后预制进仓库，服务器默认不需要 Python。已预制的 ASN 会优先从 `data/asn/` 读取；未预制的 ASN 才会从 `ipverse/as-ip-blocks` 拉取，默认同样会走 `https://gh-proxy.com/`。若服务器缺少 `nftables`、`iptables` 或 `ipset`，脚本会尝试使用系统默认软件源安装依赖；这一步可能访问发行版软件源。

默认 GitHub 访问会先经过 `https://gh-proxy.com/`，失败后尝试直连。可以用一个空格或逗号分隔的列表自定义依次尝试的代理，也可以只指定一个代理或直连：

```bash
CN_GITHUB_PROXIES="https://proxy-a.example/ https://proxy-b.example/ direct" bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply
CN_GITHUB_PROXY=https://your-proxy.example/ bash <(curl -fsSL https://gh-proxy.com/https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply
CN_GITHUB_PROXY=direct bash <(curl -fsSL https://raw.githubusercontent.com/GHUNLIL/china-region-whitelist/main/bootstrap.sh) apply
```

ASN 前缀源也可以覆盖：

```bash
sudo CN_ASN_BASE_URL=https://your-mirror.example/as-ip-blocks/as bash /opt/china-region-whitelist/install.sh update-asn
```

## 重新准备本地数据

在有外网的机器上运行：

```bash
python tools/prepare_data.py --refresh-index --force --ipdb /path/to/ipipfree.ipdb
bash tools/prepare_home_broadband_data.sh
```

然后把整个目录复制到服务器即可。
