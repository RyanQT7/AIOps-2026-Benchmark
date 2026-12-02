# AIOps 2026 Benchmark

AIOps 2026 Benchmark is a research dataset for network fault detection, classification, and root-cause localization. It combines operational telemetry from the three phases of the AIOps 2026 challenge, collected on an eight-site IPv6 testbed. The dataset pairs host, interface, routing, and traffic observations with labeled fault events and a machine-readable description of the normal network design.

The release contains **72 independently downloadable ZIP archives**, **1,201,355,965 telemetry rows**, and **737 authoritative event labels**. Telemetry is distributed as release assets. The repository contains the event labels, partition manifest, schemas, topology metadata, and extraction tool.

## Dataset coverage

Each archive covers one site and one UTC time window. All three phases cover the same eight sites. The windows in the table describe the published partitions and can contain gaps in individual telemetry streams.

| Phase | Coverage in UTC | Partitions per site | ZIP archives | Telemetry rows | Event labels |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | 2026-08-19 04:00 to 2026-09-02 04:00 | 1 | 8 | 478,275,368 | 292 |
| 2 | 2026-09-17 04:00 to 2026-09-24 04:00 | 3 | 24 | 240,558,805 | 134 |
| 3 | 2026-10-01 04:00 to 2026-10-15 04:00 | 5 | 40 | 482,521,792 | 311 |
| **Total** | **35 days of partition coverage per site** | **9** | **72** | **1,201,355,965** | **737** |

The site codes used in filenames and identifiers are `beida` (Peking University), `chengdu` (Chengdu), `guangzhou` (Guangzhou), `nanjing` (Nanjing), `shanghai` (Shanghai), `shenyang` (Shenyang), `wuhan` (Wuhan), and `xian` (Xi'an).

The full dataset is approximately **16.2 GB compressed** and **233.7 GB extracted**, using decimal units. The manifest records exact sizes, UTC windows, archive member counts, and row counts by telemetry table. The row totals combine tables with different observation units, including multiple records per device and minute. [Partition manifest](manifest.csv)

## Download and extract

1. Obtain a local checkout of the repository so you have the manifest, extraction tool, and event labels.
2. Find the partitions you need by `phase`, `site_code`, `start_utc`, and `end_utc`. Use `archive_bytes` to estimate download size and `uncompressed_bytes` to estimate extraction space. [Partition manifest](manifest.csv)
3. Download the matching ZIP files from the continuously updated `dataset` release. You can extract each archive independently with a ZIP64-capable tool or the Python 3.10+ helper below. [AIOps 2026 Benchmark release](https://github.com/RyanQT7/AIOps-2026-Benchmark/releases/tag/dataset)

To try the workflow with a single partition, download the Phase 2 archive for Chengdu covering 2026-09-19 04:00 to 2026-09-21 04:00 UTC. It is approximately 62 MB compressed and 882 MB extracted. Save the ZIP in the repository root and run the following command from that directory.

```bash
python3 tools/extract_asset.py phase2_chengdu_20260919040000_20260921040000.zip \
  --manifest manifest.csv \
  --output data/phase2
```

With `--manifest`, the helper checks the archive filename, compressed byte size, and member count against the manifest. It preserves the archive directory structure and refuses to overwrite existing files. The source partition directory identifies the site and UTC window. Inside it, Phase 1 retains `<site>_<start>_<end>_data/`, and Phases 2 and 3 retain `<site>/`. [Extraction helper](tools/extract_asset.py)

## Telemetry and time conventions

All phases provide host, interface, routing, and NetFlow telemetry. NetFlow is collected on 32 border and core routers.

Partition boundaries and telemetry timestamps use UTC. Most metrics have a nominal one-minute cadence, with gaps and multiple rows per minute possible. NetFlow retains original first and last observation times alongside its minute aggregation key. Field definitions, units, and missing-value conventions are documented separately. [Data description](DATA_DESCRIPTION.md)

## Ground truth and fault taxonomy

The repository includes all 737 authoritative English event labels as UTF-8 JSON Lines, with one event per line. Each record provides a `ground_truth_id`, an ISO 8601 UTC interval (`start_time`, `end_time`), the labeled network element (`root_cause.network_element_id`), and a major category and subcategory (`fault_category.major_category`, `fault_category.sub_category`). The root-cause ID identifies the labeled element even when symptoms appear on other devices.

| Phase | Events | Label file |
| --- | ---: | --- |
| 1 | 292 | [Phase 1 ground truth](groundtruth/phase1/ground_truth.jsonl) |
| 2 | 134 | [Phase 2 ground truth](groundtruth/phase2/ground_truth.jsonl) |
| 3 | 311 | [Phase 3 ground truth](groundtruth/phase3/ground_truth.jsonl) |

This Phase 1 example labels CPU pressure on the third service VM at Peking University.

```json
{
  "ground_truth_id": "groundtruth_0819040000_0902040000_1",
  "start_time": "2026-08-19T04:48:16.000Z",
  "end_time": "2026-08-19T05:13:35.000Z",
  "root_cause": { "network_element_id": "beida-service-vm-3" },
  "fault_category": { "major_category": "resource", "sub_category": "cpu_pressure" }
}
```

The release taxonomy defines **34 major-category and subcategory pairs** across `link`, `firewall`, `resource`, `routing`, and `service`. Use `(major_category, sub_category)` as the classification key. Subcategory names such as `rate_limit` can occur in more than one major category. The taxonomy describes fault concepts and their potential effects. [Fault taxonomy guide](docs/FAULT_TAXONOMY.md) · [Machine-readable taxonomy](metadata/fault_types.csv)

## Network design and device identifiers

The normal network design spans eight sites and 72 observed devices and applies to all three phases. It uses OSPFv3 within sites, static forwarding on firewalls, and IPv6-unicast eBGP between sites. [Network topology guide](docs/NETWORK_TOPOLOGY.md) · [Machine-readable topology](metadata/topology.json)

![Normal design of the eight-site IPv6 testbed](docs/topology.svg)

Match `root_cause.network_element_id` to `node_id` in the device inventory. To match interface observations to the interface inventory, use `node_id` and `interface_id` together. [Device inventory](metadata/nodes.csv) · [Interface inventory](metadata/interfaces.csv)

## Baselines

- [BiAn](baselines/BiAn/): an example 5-sigma detection and BiAn inference workflow.
