# Data description

The benchmark spans eight regional topologies. Phase 1 has one 14-day partition per site. Phase 2 has three partitions per site, covering two, two and three days. Phase 3 has five partitions per site, covering three, three, three, three and two days. All window boundaries fall at 04:00 UTC. The manifest gives exact windows and row counts. A window describes source coverage and may contain gaps.

## Topology and identity

| Site code | Site label |
| --- | --- |
| `beida` | Peking University |
| `chengdu` | Chengdu |
| `guangzhou` | Guangzhou |
| `nanjing` | Nanjing |
| `shanghai` | Shanghai |
| `shenyang` | Shenyang |
| `wuhan` | Wuhan |
| `xian` | Xi'an |

Region strings can carry the `ccf-aiops-` prefix. File and directory names use the source site codes. NetFlow has a short `node_key` and a longer display label in `node`; other datasets use role-like short node names. Use site and node together when joining. Public label identifiers have the form `<site-code>-<device-role>`. NetFlow node display labels retain their source role spelling and use the English region suffix.

Border routers (BR) connect sites over an eBGP transit segment. Core routers (CR) and firewalls (FW) connect routing and access segments within each site. Traffic and service VMs generate or serve benchmark traffic. Interface role labels, routing peers and observed addresses provide additional topology context. Some interface role labels are missing.

## Shared conventions

All archive members are UTF-8 CSV. Some source headers carry a UTF-8 byte order mark, so readers can use `utf-8-sig`. Preserve the source null markers when importing until you have chosen a missing-data policy. Common forms are an empty field, `NULL` and `\N`. Device names, addresses and interface IDs describe the testbed. One minute can contain several records for a device. Observations include source timestamps and numeric values. Null markers describe missing values in the supplied tables.

| Table | Time field and cadence | Identity fields |
| --- | --- | --- |
| `node_metrics` | `timestamp`, typically one minute | `region`, `node`, `node_type` |
| `interface_metrics` | `timestamp`, typically one minute | `region`, `node`, `node_type`, `interface_id`, `if_role` |
| `routing_metrics` | `timestamp`, typically one minute | `region`, `node`, `node_type`, `metric_name`, `label` |
| `netflow_5tuple_minute_readable` | `minute_utc`, one-minute aggregation key | `region_code`, `region`, `node_key`, `node`, `node_type`, `interface_id`, `if_role`, `collector_port` |

## Host resources and network interfaces

Interface telemetry is available for ens4 and ens5.

| Field(s) | Meaning and units |
| --- | --- |
| `cpu_usage` | Host CPU utilization, percentage |
| `load1`, `load5` | System load averages over 1 and 5 minutes |
| `memory_available_ratio`, `swap_used_ratio`, `filesystem_used_ratio` | Unitless fractions for available memory, occupied swap and used filesystem space |
| `disk_read_rate`, `disk_write_rate` | Disk throughput in bytes per second |
| `disk_io_util` | Source disk I/O utilization value, retained at its original scale |
| `rx_bytes_rate`, `tx_bytes_rate` | Incoming and outgoing bytes per second |
| `rx_packets_rate`, `tx_packets_rate` | Incoming and outgoing packets per second |
| `rx_drop_rate`, `tx_drop_rate`, `rx_error_rate`, `tx_error_rate` | Source rates of dropped packets and interface errors, per second |
| `carrier_changes` | Source carrier-transition count |

## Routing

`routing_metrics` is a long-format table. `metric_name` selects the interpretation of `value`, and `label` carries source attributes such as a neighbor, route, next hop, interface or collection query.

| Metric name(s) | Value |
| --- | --- |
| `bgp_peer_count`, `bgp_peer_prefix_received`, `bgp_peer_prefix_sent` | Peer and prefix counts |
| `bgp_peer_up`, `bgp_peer_uptime_seconds` | Peer status and session uptime in seconds |
| `ipv6_default_route_info`, `ipv6_route_exists`, `ipv6_route_nexthop_info` | Route and next-hop observations, interpreted with their labels |
| `ipv6_default_route_changed_total`, `ipv6_route_change_total`, `ipv6_route_count` | Source route change counters and route counts |
| `ospf6_interface_cost`, `ospf6_interface_enabled`, `ospf6_neighbor_state_code` | OSPFv3 cost, interface enablement and neighbor-state code |

State and presence values use exporter encodings.

## NetFlow

NetFlow is collected by BR and CR routers: four per region, 32 in total. FW, Traffic VM and Service VM have no independent NetFlow collector records; their traffic is observed through the routers. Associate business endpoints with devices using source and destination IP addresses in interfaces.csv. Empty NetFlow identifier fields for the other 40 devices are not applicable.

| Field(s) | Meaning and units |
| --- | --- |
| `protocol` | IP protocol number |
| `src_addr`, `dst_addr`, `src_port`, `dst_port` | Source and destination addresses and ports, where applicable |
| `packets`, `bytes` | Packet and byte counts for the aggregate |
| `flow_record_count` | Number of source flow records in the aggregate |
| `first_seen`, `last_seen` | Original first and last observation times, including subsecond precision where present |

An aggregate represents a collector/interface view of traffic. Multiple views can observe the same traffic. The first and last observation times can fall outside the minute bucket.

## Fault categories

| Major label | Examples |
| --- | --- |
| `link` | Delay, loss, rate limiting, neighbor discovery failure and VXLAN misconfiguration |
| `firewall` | ACL drops, port blocks, rule order errors, CPU pressure and default-route errors |
| `resource` | Host CPU, memory, disk I/O, disk space, process and softirq pressure |
| `routing` | BGP session or route changes, OSPFv3 neighbor or cost changes, blackholes, loops and static/default route errors |
| `service` | DNS errors and outages, HTTP failures and slowdown, authentication errors and timeout |

Available subcategories vary by phase. A ground-truth JSONL record has `ground_truth_id`, `start_time`, `end_time`, `root_cause.network_element_id`, `fault_category.major_category` and `fault_category.sub_category`. The start and end are ISO 8601 UTC timestamps. The root identifies the labeled network element, even when symptoms are visible at other devices.
## Ground truth files

The repository includes all 737 English JSONL event records under `groundtruth/phase1/ground_truth.jsonl` (292), `groundtruth/phase2/ground_truth.jsonl` (134) and `groundtruth/phase3/ground_truth.jsonl` (311). These are the authoritative labels carried forward with their original content.

## Network metadata

See [NETWORK_TOPOLOGY.md](docs/NETWORK_TOPOLOGY.md) for the normal design, [nodes.csv](metadata/nodes.csv) for exact identifier aliases and [interfaces.csv](metadata/interfaces.csv) for ULA and scoped link-local addresses. The normal configuration is common to all three phases. FW uses static routes and IPv6 forwarding, while BR/CR run FRR routing protocols. The 32 VM ens5 interfaces have no configured IP. Runtime neighbor reports can be incomplete without changing this design.
