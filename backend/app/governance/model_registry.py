"""Model release governance rules; persistence and approvals are supplied by host app."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import re
from typing import Protocol

class ReleaseState(str, Enum):
    DRAFT = "draft"
    VALIDATED = "validated"
    APPROVED = "approved"
    ACTIVE = "active"
    ROLLED_BACK = "rolled_back"
    REJECTED = "rejected"

@dataclass(frozen=True)
class ModelRelease:
    tenant_id: str
    model_name: str
    version: str
    artifact_sha256: str
    prompt_sha256: str
    benchmark_id: str
    benchmark_passed: bool
    author_user_id: str
    approver_user_id: str | None = None
    state: ReleaseState = ReleaseState.DRAFT

    def validate(self) -> None:
        if not all((self.tenant_id, self.model_name, self.version, self.benchmark_id, self.author_user_id)):
            raise ValueError("tenant, model, version, benchmark and author are required")
        if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", self.version):
            raise ValueError("version must be semantic MAJOR.MINOR.PATCH")
        for digest in (self.artifact_sha256, self.prompt_sha256):
            if not re.fullmatch(r"[a-f0-9]{64}", digest):
                raise ValueError("artifact and prompt digests must be SHA-256 hex")
        if self.approver_user_id and self.approver_user_id == self.author_user_id:
            raise ValueError("maker-checker violation: author cannot approve own release")

class RegistryStore(Protocol):
    def get(self, tenant_id: str, model_name: str, version: str) -> ModelRelease | None: ...
    def save(self, release: ModelRelease) -> None: ...
    def set_active(self, tenant_id: str, model_name: str, version: str | None) -> None: ...
    def get_active(self, tenant_id: str, model_name: str) -> str | None: ...
    def append_audit(self, event: dict) -> None: ...

class InMemoryRegistryStore:
    """Test-only store. Production must inject a durable tenant-scoped database store."""
    def __init__(self):
        self.releases = {}
        self.active = {}
        self.audit = []
    def get(self, tenant_id, model_name, version):
        return self.releases.get((tenant_id, model_name, version))
    def save(self, release):
        self.releases[(release.tenant_id, release.model_name, release.version)] = release
    def set_active(self, tenant_id, model_name, version):
        key = (tenant_id, model_name)
        previous = self.active.get(key)
        if previous and previous != version:
            old = self.releases.get((tenant_id, model_name, previous))
            if old and old.state == ReleaseState.ACTIVE:
                self.releases[(tenant_id, model_name, previous)] = ModelRelease(**{**old.__dict__, "state": ReleaseState.APPROVED})
        if version is None:
            self.active.pop(key, None)
        else:
            self.active[key] = version
    def get_active(self, tenant_id, model_name):
        return self.active.get((tenant_id, model_name))
    def append_audit(self, event):
        previous = self.audit[-1]["hash"] if self.audit else "0" * 64
        body = {**event, "previous_hash": previous}
        body["hash"] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.audit.append(body)

class ModelRegistry:
    def __init__(self, store: RegistryStore):
        self.store = store

    def _commit(self, release: ModelRelease, event: dict, active_version=...):
        atomic = getattr(self.store, "save_and_audit", None)
        if callable(atomic):
            atomic(release, event, active_version=active_version)
            return
        self.store.save(release)
        if active_version is not ...:
            self.store.set_active(release.tenant_id, release.model_name, active_version)
        self.store.append_audit(event)

    def register(self, release: ModelRelease) -> None:
        release.validate()
        if self.store.get(release.tenant_id, release.model_name, release.version):
            raise ValueError("release version already exists")
        self._commit(release, {"event":"model_release_registered","tenant_id":release.tenant_id,
            "model_name":release.model_name,"version":release.version,"state":release.state.value})

    def approve(self, tenant_id: str, model_name: str, version: str, approver_user_id: str) -> ModelRelease:
        release = self.store.get(tenant_id, model_name, version)
        if release is None:
            raise KeyError("model release not found in tenant scope")
        release.validate()
        if not release.benchmark_passed:
            raise ValueError("benchmark must pass before approval")
        if not approver_user_id or approver_user_id == release.author_user_id:
            raise ValueError("independent maker-checker approval required")
        approved = ModelRelease(**{**release.__dict__, "approver_user_id":approver_user_id, "state":ReleaseState.APPROVED})
        self._commit(approved, {"event":"model_release_approved","tenant_id":tenant_id,
            "model_name":model_name,"version":version,"approver_user_id":approver_user_id})
        return approved

    def activate(self, tenant_id: str, model_name: str, version: str) -> None:
        release = self.store.get(tenant_id, model_name, version)
        if release is None or release.state != ReleaseState.APPROVED:
            raise ValueError("only an approved release can be activated")
        previous = self.store.get_active(tenant_id, model_name)
        active = ModelRelease(**{**release.__dict__, "state":ReleaseState.ACTIVE})
        self._commit(active, {"event":"model_release_activated","tenant_id":tenant_id,
            "model_name":model_name,"version":version,"previous_version":previous}, active_version=version)

    def rollback(self, tenant_id: str, model_name: str, target_version: str) -> None:
        target = self.store.get(tenant_id, model_name, target_version)
        if target is None or target.state not in (ReleaseState.APPROVED, ReleaseState.ACTIVE, ReleaseState.ROLLED_BACK):
            raise ValueError("rollback target must be a previously approved release")
        previous = self.store.get_active(tenant_id, model_name)
        active = ModelRelease(**{**target.__dict__, "state":ReleaseState.ACTIVE})
        self._commit(active, {"event":"model_release_rollback","tenant_id":tenant_id,
            "model_name":model_name,"from_version":previous,"to_version":target_version}, active_version=target_version)
