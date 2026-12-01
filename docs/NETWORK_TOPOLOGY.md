# Network topology

The normal network design is shared by all three data phases. Eight regions contain 72 public observation devices. Region numbers 1 through 8 correspond to Peking University, Shenyang, Xi'an, Chengdu, Wuhan, Shanghai, Nanjing and Guangzhou. Their ASNs are 65001 through 65008. The ASN column on a node denotes its regional AS membership; BGP runs on BR devices.

Each region contains two border routers (BR), two core routers (CR), a firewall (FW), a traffic VM and three service VMs. BR and CR devices use CentOS 8 with FRR 7.5.1. The firewall and business VMs use Ubuntu 22.04.

![Normal network design](topology.svg)

## Regional shared networks

| Device interface | Network |
| --- | --- |
| BR ens4 | Inter-region eBGP Transit |
| BR ens5 | Regional SW-CORE |
| CR ens4 | Regional SW-CORE |
| CR ens5 | Regional SW-MID |
| FW ens4 | Regional SW-MID |
| FW ens5 | Regional SW-ACCESS |
| Traffic and Service VM ens4 | Regional SW-ACCESS |

SW-CORE, SW-MID and SW-ACCESS are shared layer-two networks. For region number Z their prefixes are fd00:Z:20::/64, fd00:Z:30::/64 and fd00:Z:40::/64. All BR transit interfaces use fd00:100:10::/64.

The 32 traffic/service VM ens5 interfaces have no configured IP addresses. Their telemetry remains available. No connection is assigned to these interfaces in the design metadata.

## IPv6 addressing

interfaces.csv contains 112 configured ULA addresses and their 112 configured link-local counterparts. Both use /64. They are separate address types on the same 112 interface records; the remaining 32 records represent the unconfigured VM ens5 interfaces.

For example, CR-1 ens4 in region 1 has fd00:1:20::11 and fe80::1:20:11. A BR transit address fd00:100:10::41 has link-local address fe80::100:10:41. Use link_local_scope_id or the device/interface pair when resolving link-local addresses.

The machine-readable interface table carries exact addresses. The network_prefix field on a relationship identifies the shared network associated with that relationship.

## OSPFv3 and regional forwarding

Each region has an independent OSPFv3 domain in area 0.0.0.0. BR participates through ens5 only. Each CR participates through ens4 and ens5. For region Z, Router IDs are Z.Z.Z.1 and Z.Z.Z.2 for BR-1 and BR-2, and Z.Z.Z.11 and Z.Z.Z.12 for CR-1 and CR-2.

Each CR has a static route to its local ACCESS prefix through FW ens4, fd00:Z:30::254. These static routes are redistributed into regional OSPFv3. BR redistributes BGP-learned external business routes into that domain.

FW enables IPv6 forwarding and uses static routing. It runs neither FRR nor OSPFv3. Its default route has two CR next hops, fd00:Z:30::1 and fd00:Z:30::2. FW ens5, fd00:Z:40::254, is the default gateway for the regional business VMs. The VMs do not perform routing forwarding.

topology.json.forwarding records these static/default routes and next hops. protocol_domains records OSPFv3 participation and redistribution.

## Inter-region eBGP

BR establishes IPv6-unicast eBGP on ens4. Each region advertises its own ACCESS business prefix. BGP propagation is limited to the eight ACCESS prefixes; CORE, MID and Transit prefixes are excluded.

The regional adjacency pairs are Peking University with Wuhan, Shanghai, Shenyang and Xi'an; Wuhan with Shanghai, Xi'an, Chengdu, Nanjing and Guangzhou; Shanghai with Shenyang, Nanjing and Guangzhou; and Xi'an with Chengdu.

Each of these 13 regional pairs has BR-1 to BR-1 and BR-2 to BR-2 adjacency, giving 26 undirected device-level eBGP relationships. Shared Transit attachments and eBGP adjacencies are separate relationship types in links.csv. The Transit address range does not imply BGP peering among every BR. The 26 sessions describe logical protocol relationships. Underlying transport and switching implementation are outside this model.

## Business hosts and observation coverage

Traffic VMs act as application clients. Service VMs carry business services such as DNS, web and authentication. The exact per-VM placement of these three services is omitted pending sufficient deployment evidence.

Node and Interface tables expose the 72 target devices and ens4/ens5 telemetry. Routing tables provide protocol observations where collected.

The files describe the confirmed normal design. Missing neighbor reports, runtime route changes and collection gaps do not remove design relationships. Baseline link bandwidth and delay are unspecified.

## Identifier mapping and graph use

nodes.csv provides globally unique node_id values, region_code, region_number, ASN, the short metric node/type, metric region string, and NetFlow node_key/node/type identifiers for collectors. NetFlow collection runs on BR and CR routers, four per region and 32 in total. FW, Traffic VM and Service VM provide no independent NetFlow collector records. Their traffic is observed by routers and associated with endpoint devices through source and destination IP addresses. Empty NetFlow identifiers on these 40 devices are not applicable; netflow_identifier_status records this explicitly.

Join metric records by region and short node name. Join interface records by node_id and interface_id. Resolve flow endpoint addresses through interfaces.csv independently of the NetFlow collecting-device identity. A flow endpoint can belong to a different node from the collector.

In links.csv, target_kind=network references a topology.json.networks object and has an empty target_interface. target_kind=node references a device/interface endpoint and denotes eBGP adjacency. This distinction supports graph-based diagnosis without expanding a shared network into inferred point-to-point wiring.
