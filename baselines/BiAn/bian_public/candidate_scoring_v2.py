#!/usr/bin/env python3
"""Rank public telemetry evidence to build BiAn RCA candidates."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any, Iterable

from .core import finite, mad, median, role_of
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .data import PublicStore as DataStore


ROUTING_ROLES = {"br-1", "br-2", "cr-1", "cr-2"}
BR_ROLES = {"br-1", "br-2"}
CR_ROLES = {"cr-1", "cr-2"}
SERVICE_ROLES = {"service-vm-1", "service-vm-2", "service-vm-3"}

SEMANTIC_ROUTE_SLOTS = {
    "route:bgp_peer_up",
    "route:bgp_peer_count",
    "route:bgp_peer_prefix_received",
    "route:bgp_peer_prefix_sent",
    "route:ospf6_neighbor_state_code",
    "route:ospf6_interface_cost",
    "route:ipv6_route_count",
    "route:ipv6_route_exists",
    "route:ipv6_default_route_changed_total",
    "route:ipv6_route_change_total",
    "route:ipv6_route_nexthop_info",
}

SEMANTIC_INTERFACE_SLOTS = {
    "carrier_changes",
    "rx_drop_rate",
    "tx_drop_rate",
    "rx_error_rate",
    "tx_error_rate",
}

STATE_SLOTS = {
    "route:bgp_peer_up",
    "route:bgp_peer_count",
    "route:ospf6_neighbor_state_code",
    "route:ipv6_route_exists",
}


def _range(start: int, stop: int) -> range:
    return range(max(0, start), max(0, stop))


def _finite_values(arr: Any, indexes: Iterable[int]) -> list[float]:
    return [float(arr[i]) for i in indexes if finite(arr[i])]


def event_ranges(store: DataStore, event: dict[str, Any], context_minutes: int = 15) -> tuple[range, range, range]:
    start = int(event["start_idx"])
    end = int(event["end_idx"])
    return (
        _range(start - context_minutes, start),
        _range(start, min(store.n, end + 1)),
        _range(min(store.n, end + 1), min(store.n, end + 1 + context_minutes)),
    )


def _percentile(values: list[float], p: float, default: float = 0.0) -> float:
    if not values:
        return default
    ordered = sorted(values)
    pos = (len(ordered) - 1) * p
    low = int(pos)
    high = min(len(ordered) - 1, low + 1)
    fraction = pos - low
    return ordered[low] * (1.0 - fraction) + ordered[high] * fraction


class CandidateScorerV2:
    """Semantic-first candidate ranking over all legal network elements."""

    def __init__(self, store: DataStore, config: dict[str, Any] | None = None):
        self.store = store
        self.config = {
            "context_minutes": 15,
            "semantic_base": 12.0,
            "semantic_persistence_weight": 2.0,
            "semantic_recovery_bonus": 2.0,
            "generic_cap": 8.0,
            "generic_weight": 0.9,
            "generic_persistence_weight": 0.65,
            "generic_recovery_bonus": 0.5,
            "routing_role_bonus": 2.5,
            "wrong_role_penalty": 1.5,
            "downstream_penalty": 1.75,
            "service_path_bonus": 0.8,
            "service_direct_evidence_bonus": 1.5,
            "traffic_source_composite_bonus": 3.5,
            "candidate_pool_size": 20,
        }
        if config:
            self.config.update(config)
        self.entity_slots: dict[str, list[tuple[str, Any]]] = defaultdict(list)
        for (entity, slot), arr in store.features.items():
            self.entity_slots[entity].append((slot, arr))
        self.global_stats: dict[str, tuple[float, float, float, float]] = {}
        self.slot_floors: dict[str, float] = {}
        slot_values: dict[str, list[float]] = defaultdict(list)
        for (_, slot), arr in store.features.items():
            slot_values[slot].extend(float(x) for x in arr if finite(x))
        for slot, vals in slot_values.items():
            center = median(vals, float("nan"))
            q1 = _percentile(vals, 0.25, float("nan"))
            q3 = _percentile(vals, 0.75, float("nan"))
            scale = max(
                mad(vals, center, 0.0) * 1.4826,
                (q3 - q1) * 0.7413 if finite(q1) and finite(q3) else 0.0,
                1e-9,
            )
            self.global_stats[slot] = (center, scale, q1, q3)
            self.slot_floors[slot] = self._metric_floor(slot, center, vals)

    @staticmethod
    def _metric_floor(slot: str, center: float, values: list[float]) -> float:
        """Return an absolute semantic floor, avoiding zero-baseline inflation."""

        name = slot.rsplit(":", 1)[-1]
        positive = [abs(x) for x in values if finite(x) and abs(x) > 0]
        positive_median = median(positive, 0.0)
        maximum = max((abs(x) for x in values if finite(x)), default=0.0)
        if name in {"load1", "load5"}:
            return 0.05 if maximum <= 5.0 else 0.5
        if name == "cpu_usage":
            return 0.05 if maximum <= 2.0 else 5.0
        if name in {"memory_available_ratio", "swap_used_ratio", "filesystem_used_ratio", "inode_used_ratio", "open_fd_ratio", "success_rate"}:
            return 0.02
        if name in {"latency", "p95"}:
            return max(0.005, positive_median * 0.05)
        if name in {"process_count", "carrier_changes"}:
            return max(1.0, positive_median * 0.05)
        if name in {"error", "failed", "timeout", "batches_failed", "batches_timeout"}:
            return max(1.0, positive_median * 0.05)
        if name in {"requests", "success", "qps"}:
            return max(1.0, positive_median * 0.05)
        if name.endswith("bytes_rate") or name.endswith("packets_rate"):
            return max(1.0, positive_median * 0.05)
        if name.endswith("drop_rate") or name.endswith("error_rate"):
            return max(0.005, positive_median * 0.05)
        if name in {"disk_io_util"}:
            return 0.05
        return max(1e-3, positive_median * 0.02, abs(center) * 0.01)

    @staticmethod
    def _abnormal_direction(slot: str, delta: float) -> bool:
        name = slot.rsplit(":", 1)[-1]
        if name in {"success_rate", "memory_available_ratio"}:
            return delta < 0
        if name in {"load1", "load5", "cpu_usage", "swap_used_ratio", "filesystem_used_ratio", "inode_used_ratio", "open_fd_ratio", "process_count", "disk_io_util", "error", "failed", "timeout", "batches_failed", "batches_timeout", "latency", "p95", "rx_drop_rate", "tx_drop_rate", "rx_error_rate", "tx_error_rate", "carrier_changes"}:
            return delta > 0
        return True

    def _continuous_signal(self, slot: str, arr: Any, pre: range, during: range, post: range) -> dict[str, Any] | None:
        before_values = _finite_values(arr, pre)
        fault_values = _finite_values(arr, during)
        post_values = _finite_values(arr, post)
        if not before_values or not fault_values:
            return None
        before = median(before_values, float("nan"))
        fault = median(fault_values, float("nan"))
        after = median(post_values, float("nan")) if post_values else float("nan")
        delta = fault - before
        if not self._abnormal_direction(slot, delta):
            return None
        center, global_scale, q1, q3 = self.global_stats.get(slot, (before, 0.0, before, before))
        floor = self.slot_floors.get(slot, self._metric_floor(slot, center, before_values + fault_values))
        local_scale = mad(before_values, before, 0.0) * 1.4826
        robust_scale = max(local_scale, global_scale, floor)
        # A relative ratio is never used here.  Both the robust scale and an
        # absolute semantic floor must agree before a continuous signal grows.
        z = abs(delta) / robust_scale
        absolute = abs(delta) / floor
        effect = min(float(self.config["generic_cap"]), 0.7 * min(z, 8.0) + 0.3 * min(absolute, 8.0))
        if effect < 0.25:
            return None
        gate = max(local_scale * 1.5, abs(delta) * 0.35, floor * 0.75)
        persistence = sum(abs(value - before) >= gate for value in fault_values) / len(fault_values)
        recovery = bool(post_values) and abs(after - before) <= max(abs(delta) * 0.5, robust_scale * 2.0, floor)
        contribution = effect * (0.35 + float(self.config["generic_persistence_weight"]) * persistence)
        if recovery:
            contribution += float(self.config["generic_recovery_bonus"])
        return {
            "slot": slot,
            "family": slot.split(":", 1)[0],
            "direction": "up" if delta >= 0 else "down",
            "kind": "continuous",
            "tier": "generic",
            "semantic_type": None,
            "pre": before,
            "fault": fault,
            "post": after,
            "delta": delta,
            "effect": effect,
            "persistence": persistence,
            "recovery": recovery,
            "robust_scale": robust_scale,
            "absolute_floor": floor,
            "new_score_contribution": contribution,
        }

    @staticmethod
    def _semantic_kind(slot: str, before: float, fault: float, after: float, delta: float, during_values: list[float]) -> tuple[str | None, str, float]:
        """Classify a state/control-plane transition without using GT."""

        if slot == "route:bgp_peer_up" and before >= 0.5 and fault < 0.5:
            return "bgp_peer_established_to_down", "S", 15.0
        if slot in {"route:bgp_peer_count", "route:bgp_peer_prefix_received", "route:bgp_peer_prefix_sent"} and before > 0 and fault <= max(0.0, before * 0.2):
            return "bgp_peer_or_prefix_loss", "S", 13.0
        if slot == "route:ospf6_neighbor_state_code" and abs(delta) > 0.1:
            return "ospf6_neighbor_state_transition", "S", 14.0
        if slot == "route:ipv6_route_exists" and before >= 0.5 and fault < 0.5:
            return "route_membership_missing", "S", 13.0
        if slot == "route:ipv6_default_route_changed_total" and sum(x > 0 for x in during_values) > 0:
            return "default_route_change_event", "S", 12.0
        if slot == "route:ipv6_route_change_total" and sum(x > 0 for x in during_values) > 0:
            return "route_membership_change_event", "A", 9.0
        if slot == "route:ospf6_interface_cost" and abs(delta) >= max(1.0, abs(before) * 0.2):
            return "ospf6_interface_cost_change", "A", 9.0
        if slot in {"route:ipv6_route_count"} and before > 0 and fault <= before * 0.5:
            return "route_count_drop", "A", 8.0
        if slot.startswith("if:") and slot.rsplit(":", 1)[-1] in SEMANTIC_INTERFACE_SLOTS and delta > 0:
            return "interface_error_or_drop_event", "A", 6.0
        return None, "generic", 0.0

    def _semantic_signal(self, slot: str, arr: Any, pre: range, during: range, post: range) -> dict[str, Any] | None:
        if slot not in SEMANTIC_ROUTE_SLOTS and not (slot.startswith("if:") and slot.rsplit(":", 1)[-1] in SEMANTIC_INTERFACE_SLOTS):
            return None
        before_values = _finite_values(arr, pre)
        fault_values = _finite_values(arr, during)
        post_values = _finite_values(arr, post)
        if not before_values or not fault_values:
            return None
        before = median(before_values, float("nan"))
        fault = median(fault_values, float("nan"))
        after = median(post_values, float("nan")) if post_values else float("nan")
        delta = fault - before
        kind, tier, base = self._semantic_kind(slot, before, fault, after, delta, fault_values)
        if kind is None:
            return None
        # Counter events may be brief; state changes require persistence.
        if slot.endswith("change_total") or slot.endswith("changed_total"):
            hits = sum(x > 0 for x in fault_values)
        elif slot in {"route:bgp_peer_up", "route:ipv6_route_exists"}:
            hits = sum(x < 0.5 for x in fault_values)
        elif slot == "route:ospf6_neighbor_state_code":
            hits = sum(abs(x - before) > 0.1 for x in fault_values)
        else:
            hits = sum(abs(x - before) >= max(abs(delta) * 0.35, 1e-9) for x in fault_values)
        persistence = hits / len(fault_values)
        recovery = bool(post_values) and abs(after - before) <= max(abs(delta) * 0.5, 1.0)
        score = base + float(self.config["semantic_persistence_weight"]) * persistence
        if recovery:
            score += float(self.config["semantic_recovery_bonus"])
        return {
            "slot": slot,
            "family": slot.split(":", 1)[0],
            "direction": "up" if delta >= 0 else "down",
            "kind": "semantic",
            "tier": tier,
            "semantic_type": kind,
            "pre": before,
            "fault": fault,
            "post": after,
            "delta": delta,
            "effect": base,
            "persistence": persistence,
            "recovery": recovery,
            "robust_scale": None,
            "absolute_floor": None,
            "new_score_contribution": score,
        }

    @staticmethod
    def _role_bonus(role: str, signals: list[dict[str, Any]]) -> float:
        bonus = 0.0
        for signal in signals:
            slot = signal["slot"]
            if slot.startswith("route:bgp"):
                bonus += 2.5 if role in BR_ROLES else -1.0 if role not in ROUTING_ROLES else 0.5
            elif slot.startswith("route:ospf6"):
                bonus += 2.0 if role in ROUTING_ROLES else -1.0
            elif slot.startswith("route:"):
                bonus += 1.5 if role in ROUTING_ROLES else -0.5
            elif slot.startswith("if:"):
                interface = slot.split(":", 2)[1]
                if role in BR_ROLES and interface == "ens4":
                    bonus += 0.5
                elif role in CR_ROLES and interface in {"ens4", "ens5"}:
                    bonus += 0.5
                elif role == "fw" and interface in {"ens4", "ens5"}:
                    bonus += 0.5
        return bonus

    def _score_entity(self, entity: str, pre: range, during: range, post: range) -> dict[str, Any]:
        role = role_of(entity)
        semantic: list[dict[str, Any]] = []
        generic: list[dict[str, Any]] = []
        for slot, arr in self.entity_slots.get(entity, []):
            signal = self._semantic_signal(slot, arr, pre, during, post)
            if signal is not None:
                semantic.append(signal)
                # A semantic signal is not also counted as a generic delta.
                continue
            signal = self._continuous_signal(slot, arr, pre, during, post)
            if signal is not None:
                generic.append(signal)
        semantic.sort(key=lambda x: (-x["new_score_contribution"], x["slot"]))
        generic.sort(key=lambda x: (-x["new_score_contribution"], x["slot"]))
        semantic_total = 0.0
        for index, signal in enumerate(semantic[:3]):
            semantic_total += signal["new_score_contribution"] * (1.0 if index == 0 else 0.45)
        generic_total = sum(x["new_score_contribution"] for x in generic[:4]) * float(self.config["generic_weight"])
        role_bonus = self._role_bonus(role, semantic + generic)
        flow_signals = [x for x in generic if x["slot"].startswith("flow:")]
        path_bonus = float(self.config["service_path_bonus"]) if flow_signals and role in SERVICE_ROLES else 0.0
        # A traffic VM is an identified source endpoint.  Its own ens4 load
        # and host pressure are two independent families; retain this
        # workload identity as a bounded composite instead of treating either
        # bytes or CPU as a standalone root-cause answer.
        traffic_if = [
            x for x in generic
            if x["slot"].startswith("if:ens4:")
            and x["slot"].rsplit(":", 1)[-1] in {"rx_packets_rate", "tx_packets_rate", "rx_bytes_rate", "tx_bytes_rate"}
            and x["effect"] >= 1.0 and x["persistence"] >= 0.35
        ]
        traffic_host = [
            x for x in generic
            if x["slot"] in {"node:cpu_usage", "node:load1", "node:load5"}
            and x["effect"] >= 1.0 and x["persistence"] >= 0.35
        ]
        source_composite_bonus = 0.0
        if role == "traffic-vm" and traffic_if and traffic_host:
            source_composite_bonus = float(self.config["traffic_source_composite_bonus"])
        service_direct_bonus = 0.0
        if role in SERVICE_ROLES:
            service_direct = [
                x for x in flow_signals
                if x["slot"].rsplit(":", 1)[-1] in {"error", "failed", "timeout", "latency", "p95", "success_rate"}
                and x["effect"] >= 1.5 and x["persistence"] >= 0.5
            ]
            if service_direct:
                service_direct_bonus = float(self.config["service_direct_evidence_bonus"])
        return {
            "network_element_id": entity,
            "region": entity.split("-", 1)[0],
            "role": role,
            "score": semantic_total + generic_total + role_bonus + path_bonus + source_composite_bonus + service_direct_bonus,
            "semantic_score": semantic_total,
            "generic_score": generic_total,
            "role_bonus": role_bonus,
            "path_bonus": path_bonus,
            "source_composite_bonus": source_composite_bonus,
            "service_direct_bonus": service_direct_bonus,
            "semantic_signals": semantic[:8],
            "generic_signals": generic[:8],
            "signals": semantic[:4] + generic[:4],
        }

    def rank(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        pre, during, post = event_ranges(self.store, event, int(self.config["context_minutes"]))
        details = [self._score_entity(entity, pre, during, post) for entity in self.store.entities]
        strong_route = any(
            item["role"] in ROUTING_ROLES and item["semantic_score"] >= 8.0
            for item in details
        )
        if strong_route:
            for item in details:
                if item["role"] in SERVICE_ROLES or item["role"] == "traffic-vm":
                    has_direct = any(signal["tier"] in {"S", "A"} for signal in item["semantic_signals"])
                    has_service_direct = item.get("service_direct_bonus", 0.0) > 0.0
                    if not has_direct and not has_service_direct:
                        item["score"] -= float(self.config["downstream_penalty"])
                        item["downstream_penalty"] = float(self.config["downstream_penalty"])
        for item in details:
            # No generic metric is allowed to create an arbitrary routing
            # candidate without a routing signal.  Conversely, a large local
            # CPU/resource event is retained because it can be a real root.
            if item["role"] not in ROUTING_ROLES and any(s["slot"].startswith("route:") for s in item["signals"]):
                item["score"] -= float(self.config["wrong_role_penalty"])
        details.sort(key=lambda item: (-item["score"], -item["semantic_score"], item["network_element_id"]))
        for rank, item in enumerate(details, 1):
            item["rank"] = rank
            item["score"] = round(item["score"], 6)
            item["semantic_score"] = round(item["semantic_score"], 6)
            item["generic_score"] = round(item["generic_score"], 6)
            item["role_bonus"] = round(item["role_bonus"], 6)
            item["path_bonus"] = round(item["path_bonus"], 6)
            item["source_composite_bonus"] = round(item.get("source_composite_bonus", 0.0), 6)
            item["service_direct_bonus"] = round(item.get("service_direct_bonus", 0.0), 6)
            for signal in item["signals"]:
                for key in ("pre", "fault", "post", "delta", "effect", "persistence", "new_score_contribution"):
                    if key in signal and isinstance(signal[key], float) and finite(signal[key]):
                        signal[key] = round(signal[key], 6)
        return details


def compact_top(items: list[dict[str, Any]], limit: int = 20) -> list[str]:
    return [item["network_element_id"] for item in items[:limit]]
