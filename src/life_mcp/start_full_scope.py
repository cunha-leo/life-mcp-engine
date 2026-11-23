"""Versioned Start-Full stage catalogue (v1.6 extension proposal).

Preserves the canonical E1-E11 order from the 19-Nov v1.5 source. Adds one
operational-context E12 so new assistants locate recoveries and actual system
topology. Technical incident investigation is on demand, not a side effect of
normal assimilation. Stage completion still requires independently verifiable
source receipts; this module does NOT assert any source has been read.
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum


PROTOCOL_VERSION = "1.6-PROPOSED"
BASE_STAGE_COUNT = 11


class SourceKind(str, Enum):
    DOCUMENT = "DOCUMENT"
    LIVE_REGISTRY = "LIVE_REGISTRY"
    RECOVERY_MANIFEST = "RECOVERY_MANIFEST"
    CODE = "CODE"
    OPERATIONS = "OPERATIONS"
    TOOLING = "TOOLING"


@dataclass(frozen=True)
class Stage:
    number: int
    label: str
    scope: tuple[str, ...]
    conditional_diagnostics: bool = False


STAGES: tuple[Stage, ...] = (
    Stage(1,"Base LIFE",("LIFE/00-Core/Manifesto","AGENTS","Capitulo 1 e 2")),
    Stage(2,"Starts",("LIFE/00-Core/Starts","LIFE/00-Core/Start-Full")),
    Stage(3,"Career",("LIFE/02-Professional/Career",)),
    Stage(4,"Mobility e Abstracted",("LIFE/01-Personal/Mobility","LIFE/03-Knowledge/Abstracted")),
    Stage(5,"UpexFlow Hub / Comercial",("LIFE/04-Ventures/UpexFlow/Hub","01-Comercial")),
    Stage(6,"UpexFlow Hub / Site",("LIFE/04-Ventures/UpexFlow/Hub","02-Construcao-do-Site")),
    Stage(7,"UpexFlow Hub / Projetos",("LIFE/04-Ventures/UpexFlow/Hub","03-Projetos")),
    Stage(8,"Automation / Pixel",("LIFE/03-Knowledge/Exploration/Automation","Comunidade Pixel")),
    Stage(9,"Automation / MDA",("LIFE/03-Knowledge/Exploration/Automation","MDA-Luciana Papini")),
    Stage(10,"Automation / AutomatikLabs",("LIFE/03-Knowledge/Exploration/Automation","AutomatikLabs")),
    Stage(11,"Automation / Biblioteca",("LIFE/03-Knowledge/Exploration/Automation","04-Biblioteca")),
    Stage(12,"Topologia Operacional, Recovery e Sustentacao",(
        "LIFE/00-Core/Registry/REGISTRY.json",
        "LIFE/00-Core/Starts/START-HERE-LIFE-RECOVERY.md",
        "LIFE/00-Core/MemoryIA/Recovery/RECOVERY-MANIFEST.json",
        "LIFE/03-Knowledge/AI-Tooling",
        "github:cunha-leo/life-mcp-engine",
        "n8n:5D3heJuEuFNM8iLh",
        "postgres:life_mcp_db/life",
        "vps:Hostinger/EasyPanel/LIFE",
    ), conditional_diagnostics=True),
)
LATEST_STAGE = STAGES[-1].number


@dataclass(frozen=True)
class OperationalPointer:
    source: str
    source_id: str | None
    purpose: str
    status: str  # verified, missing, stale, not_accessible
    checked_at: str | None = None


def stage(number: int) -> Stage:
    if not 1 <= number <= LATEST_STAGE:
        raise ValueError(f"Stage must be E1-E{LATEST_STAGE}")
    return STAGES[number - 1]


def operational_e12_map(*, pointers: tuple[OperationalPointer, ...]) -> dict:
    """Requirements for E12; never infer live service health from R15 history."""
    required=("registry","recovery_start","recovery_manifest",
              "tooling","github","n8n","postgres","vps")
    by_source={x.source:x for x in pointers}
    if len(by_source)!=len(pointers):
        raise ValueError("Duplicate operational pointer")
    missing=[name for name in required if name not in by_source]
    incomplete=[name for name in required if name in by_source
                and by_source[name].status!="verified"]
    return {
        "stage": "E12",
        "protocol": PROTOCOL_VERSION,
        "ready": not missing and not incomplete,
        "missing": missing,
        "unverified": incomplete,
        "pointers":[vars(x) for x in pointers],
        "diagnosis_run": False,
        "production_change_performed": False,
    }


INCIDENT_FLOW = (
    "CLASSIFY_INCIDENT_AND_SCOPE",
    "READ_LATEST_CANONICAL_STATE_AND_R_MANIFEST",
    "READ_CURRENT_GITHUB_AND_DEPLOYMENT_EVIDENCE",
    "CHECK_APPROVED_OBSERVABILITY_ENDPOINTS_AND_LOGS",
    "CORRELATE_N8N_REQUEST_ID_AND_POSTGRES_EVENTS",
    "COMPARE_EXPECTED_AND_OBSERVED",
    "PROPOSE_ROOT_CAUSE_AND_REVERSIBLE_REMEDIATION",
    "AUTHORIZE_WRITE_AND_VERIFY_BACKUP_IF_REQUIRED",
    "APPLY_SMALLEST_PERMITTED_FIX",
    "TEST_READBACK_AND_REGRESSION",
    "RECORD_EVIDENCE_LEDGER_AND_HANDOFF",
)


def incident_plan(*, incident: str, authorized_surfaces: frozenset[str],
                  allow_mutation: bool = False) -> dict:
    """No arbitrary endpoint probing or remote commands without trusted scope."""
    if not incident.strip():
        raise ValueError("Incident description required")
    allowed={"registry","recovery","github","n8n","postgres","vps","ai-tooling"}
    if not authorized_surfaces <= allowed:
        raise PermissionError("Unknown technical surface")
    return {
        "contract":"life.incident.plan.v1",
        "incident":incident,
        "read_only":not allow_mutation,
        "authorized_surfaces":sorted(authorized_surfaces),
        "steps":INCIDENT_FLOW,
        "state":"PLAN_ONLY",
        "root_cause_verified":False,
        "production_change_performed":False,
        "rule":"Access credentials and production changes require independent trusted authorization.",
    }
