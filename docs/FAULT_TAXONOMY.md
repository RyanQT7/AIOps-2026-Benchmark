# Fault taxonomy

The taxonomy contains 34 major-category/subcategory pairs across five major categories: link, firewall, resource, routing and service. The exact release labels are preserved.

Definitions describe general fault concepts and potential effects. They do not specify experimental implementation, operating parameters, affected devices, direction, duration or fixed observable signatures. More detailed design documentation may refine these descriptions.

The official local challenge catalog provides 28 category pairs. Six additional release labels are retained without inventing official catalog codes. The official_fault_name column preserves supplied catalog names, including spellings that differ from the subcategory. Use major_category and sub_category together as the classification key.

| Major category | Subcategory | English name | Definition | Potential effect |
| --- | --- | --- | --- | --- |
| firewall | acl_drop | ACL drop | Access-control policy denies matching traffic. | Selective reachability or application failures. |
| firewall | cpu_pressure | CPU pressure | CPU pressure reduces the firewall host's available processing capacity. | Slower packet processing or degraded forwarding. |
| firewall | default_route_error | Firewall default-route error | The firewall's default forwarding route is incorrect. | Traffic requiring a default route can be misdirected or lost. |
| firewall | port_block | Port blocking | Traffic associated with a transport service port is denied. | Affected services become unreachable while other traffic may continue. |
| firewall | rate_limit | Rate limiting | A firewall policy constrains the permitted traffic rate. | Reduced throughput and possible queuing or drops. |
| firewall | rule_order_error | Policy rule ordering error | Policy evaluation order produces an unintended decision. | Legitimate traffic may be denied or incorrectly permitted. |
| link | delay | Link delay | Increased packet transit delay. | Higher application response time and transport latency. |
| link | loss | Packet loss | Packets fail to reach the receiving endpoint. | Retransmissions, reduced throughput or request failures. |
| link | ndp_failure | Neighbor discovery failure | IPv6 neighbor discovery fails to resolve or maintain a required neighbor. | Local-link delivery failure and lost reachability. |
| link | rate_limit | Rate limiting | A link or policy constrains the allowed traffic rate. | Reduced throughput and possible queuing or drops. |
| link | vxlan_misconfig | VXLAN misconfiguration | A VXLAN configuration inconsistency disrupts intended overlay behavior. | Overlay connectivity or delivery failure. |
| resource | cpu_pressure | CPU pressure | CPU demand reduces available processing capacity. | Slower processing, queue buildup or degraded forwarding and service response. |
| resource | disk_io_pressure | Disk I/O pressure | Storage I/O demand competes for device capacity. | Longer I/O waits and slower dependent operations. |
| resource | disk_space_low | Low disk space | Insufficient available filesystem space. | Write failures and disruption of dependent processes. |
| resource | memory_pressure | Memory pressure | Available memory becomes constrained. | Allocation delays, process instability or degraded service response. |
| resource | process_pressure | Process pressure | Process activity places pressure on host process-management or scheduling resources. | Reduced host responsiveness or impaired process handling. |
| resource | softirq_pressure | Softirq pressure | Software-interrupt processing consumes host processing capacity. | Reduced packet-processing capacity or higher latency. |
| routing | bgp_route_filter | BGP route filtering anomaly | BGP filtering prevents the intended exchange or acceptance of routes. | Missing reachability or unexpected route selection. |
| routing | bgp_route_flap | BGP route flap | BGP route availability or selection changes repeatedly. | Routing instability and intermittent connectivity. |
| routing | bgp_session_down | BGP session down | A BGP peering session becomes unavailable. | Route withdrawal and possible loss or change of reachability. |
| routing | blackhole | Routing blackhole | Forwarded traffic reaches a path that provides no onward delivery. | Loss of reachability for affected destinations. |
| routing | long_path_interruption | Multi-hop path interruption | Disruption of connectivity along a network path spanning multiple hops. | Loss or degradation of end-to-end reachability. |
| routing | ospf6_cost_anomaly | OSPFv3 cost anomaly | An OSPFv3 interface cost is inconsistent with intended path selection. | Unexpected paths or reduced service quality. |
| routing | ospf6_interface_flap | OSPFv3 interface flap | Repeated changes in an interface's availability or participation in OSPFv3. | Adjacency churn and repeated route convergence. |
| routing | ospf6_neighbor_down | OSPFv3 neighbor down | An OSPFv3 neighbor relationship is lost. | Topology reconvergence and possible reachability changes. |
| routing | route_loop | Routing loop | Forwarding revisits nodes instead of progressing toward the destination. | Packet expiry, increased latency and delivery failure. |
| routing | wrong_default_route | Incorrect default route | The default route directs unmatched destinations incorrectly. | Misrouting or loss for destinations relying on that route. |
| routing | wrong_static_route | Incorrect static route | A configured static route selects an incorrect path. | Traffic misdirection or destination unreachability. |
| service | auth_error | Authentication error | The authentication service fails to perform the expected authentication behavior or returns errors. | Failed authentication and interrupted access. |
| service | auth_timeout | Authentication timeout | Authentication fails to complete within the expected time. | Login delays and failed dependent operations. |
| service | dns_down | DNS service unavailable | The DNS service cannot provide expected responses. | Name-resolution failures and dependent service failures. |
| service | dns_wrong_record | Incorrect DNS record | DNS returns incorrect record data. | Clients may contact an incorrect endpoint or fail to connect. |
| service | web_5xx | HTTP server errors | Web requests receive HTTP server-error responses. | Failed web operations. |
| service | web_slow | Slow web service | Web service response time is degraded. | Longer requests and possible client timeouts. |

The six additional labels are link/ndp_failure, link/vxlan_misconfig, routing/bgp_route_filter, routing/long_path_interruption, routing/ospf6_interface_flap and routing/route_loop. The metadata supplies no category frequencies, phase-specific category priors or device-to-fault assignments.
