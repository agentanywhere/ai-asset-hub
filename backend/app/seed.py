"""Seed demo data idempotently by ensuring named demo assets exist."""
import logging
from app.core.database import AsyncSessionLocal
from app.core.config import settings
from app.core.auth import hash_password
from app.core.startup_checks import deployment_looks_like_production
from app.models import User, Role
from app.models.model_asset import ModelAsset, ModelVersion
from app.models.dataset_asset import DatasetAsset, DatasetVersion
from app.models.prompt_asset import PromptAsset, PromptVersion
from app.models.application_asset import ApplicationAsset
from app.models.tool_asset import ToolAsset
from app.models.artifact_asset import ArtifactAsset
from sqlalchemy import select

log = logging.getLogger(__name__)


async def _get_or_none(db, model, name_attr: str, name: str):
    result = await db.execute(select(model).where(getattr(model, name_attr) == name))
    return result.scalar_one_or_none()


async def ensure_admin_user() -> None:
    """Create the configured admin user if missing. Always safe to call on boot.

    ADMIN_PASSWORD is bootstrap-only unless ADMIN_PASSWORD_RESET is set, in which
    case an existing admin's hash is replaced once (log loudly and remove the flag).
    """
    async with AsyncSessionLocal() as db:
        try:
            existing_admin = await db.execute(
                select(User).where(User.email == settings.admin_email)
            )
            admin = existing_admin.scalar_one_or_none()
            if admin is None:
                admin = User(
                    email=settings.admin_email,
                    hashed_password=hash_password(settings.admin_password),
                    role=Role.ADMIN,
                    full_name="Admin",
                )
                db.add(admin)
                await db.commit()
                log.info("Default admin user created: %s", settings.admin_email)
            else:
                if settings.admin_password_reset:
                    admin.hashed_password = hash_password(settings.admin_password)
                    await db.commit()
                    log.warning(
                        "ADMIN_PASSWORD_RESET applied for account %s; "
                        "remove ADMIN_PASSWORD_RESET from the environment now",
                        settings.admin_email,
                    )
                else:
                    await db.commit()
        except Exception as e:
            log.exception("ensure_admin_user failed (startup continues): %s", e)
            await db.rollback()


async def ensure_demo_user() -> None:
    """Provision or revoke the demo viewer account based on DEMO_MODE.

    When demo mode is off, any user at DEMO_EMAIL is deactivated so a previously
    published password cannot still authenticate. When on, the account is a
    Role.VIEWER whose password hash tracks DEMO_PASSWORD (published by design).
    Misconfiguration (mode on without email/password) is refused by the startup
    guard, not silently ignored here.
    """
    async with AsyncSessionLocal() as db:
        try:
            email = (settings.demo_email or "").strip()
            if not settings.demo_mode:
                if not email:
                    return
                existing = (
                    await db.execute(select(User).where(User.email == email))
                ).scalar_one_or_none()
                if existing is not None and existing.is_active:
                    existing.is_active = False
                    await db.commit()
                    log.info("Demo user deactivated (DEMO_MODE=false): %s", email)
                else:
                    await db.commit()
                return

            # demo_mode true — guard already required email and password when strict.
            if not email or not settings.demo_password:
                log.warning(
                    "ensure_demo_user skipped: DEMO_MODE=true but DEMO_EMAIL or "
                    "DEMO_PASSWORD is unset"
                )
                return

            existing = (
                await db.execute(select(User).where(User.email == email))
            ).scalar_one_or_none()
            if existing is None:
                demo = User(
                    email=email,
                    hashed_password=hash_password(settings.demo_password),
                    role=Role.VIEWER,
                    full_name="Demo",
                    is_active=True,
                )
                db.add(demo)
                await db.commit()
                log.info("Demo user created: %s (role=viewer)", email)
            else:
                existing.is_active = True
                existing.role = Role.VIEWER
                existing.hashed_password = hash_password(settings.demo_password)
                await db.commit()
                log.info("Demo user refreshed: %s (role=viewer, active)", email)
        except Exception as e:
            log.exception("ensure_demo_user failed (startup continues): %s", e)
            await db.rollback()


def _refuse_demo_seed_on_production() -> bool:
    """True when the caller must not plant demo catalogue rows.

    Judged on deployment identity (public frontend/API URLs), not on SEED_DEMO.
    A flag that can still express the unsafe state is how this returns next quarter.
    """
    if not deployment_looks_like_production(settings):
        return False
    fe = (settings.frontend_base_url or "").strip() or "(unset)"
    api = (settings.api_public_url or "").strip() or "(unset)"
    log.warning(
        "Refusing demo catalogue seed on a production-shaped deployment "
        "(SEED_DEMO=%s frontend_base_url=%s api_public_url=%s). "
        "Demo assets are not created.",
        settings.seed_demo,
        fe,
        api,
    )
    return True


async def seed_demo_assets() -> None:
    """Idempotent demo catalogue. Gated by SEED_DEMO (or POST /demo/seed).

    Production-shaped hosts refuse even when SEED_DEMO=true.
    """
    if _refuse_demo_seed_on_production():
        return
    async with AsyncSessionLocal() as db:
        try:
            # ----- Models (with tags for discovery) -----
            if await _get_or_none(db, ModelAsset, "name", "finance-risk-model") is None:
                m1 = ModelAsset(
                    name="finance-risk-model",
                    description="Credit risk classification model for loan applications.",
                    owner="risk-team",
                    license="internal",
                    tags=["finance", "fraud", "classification"],
                )
                db.add(m1)
                await db.flush()
                db.add(ModelVersion(model_id=m1.id, version="1.0", framework="pytorch", task="classification", metadata_={"owner": "risk-team"}))
                db.add(ModelVersion(model_id=m1.id, version="1.1", framework="pytorch", task="classification", metadata_={"improved": True}))

            if await _get_or_none(db, ModelAsset, "name", "demo-llm-13b") is None:
                m2 = ModelAsset(name="demo-llm-13b", description="LLM for text generation", owner="ml-team", license="internal", tags=["nlp", "generation"])
                db.add(m2)
                await db.flush()
                db.add(ModelVersion(model_id=m2.id, version="1.0", framework="pytorch", task="text-generation"))

            if await _get_or_none(db, ModelAsset, "name", "demo-embedding-small") is None:
                m3 = ModelAsset(name="demo-embedding-small", description="Embeddings for RAG pipelines", owner="ai-team", tags=["rag", "embeddings"])
                db.add(m3)
                await db.flush()
                db.add(ModelVersion(model_id=m3.id, version="1.0", framework="custom", task="embeddings"))

            # ----- Datasets -----
            if await _get_or_none(db, DatasetAsset, "name", "customer_support_dataset") is None:
                d1 = DatasetAsset(name="customer_support_dataset", description="RAG dataset for support", owner="support-team", tags=["rag", "support"])
                db.add(d1)
                await db.flush()
                db.add(DatasetVersion(
                    dataset_id=d1.id,
                    version="1.2",
                    type_="rag",
                    format_="json",
                    content_kind="uploaded",
                    storage_path="datasets/support/v1.2",
                ))

            if await _get_or_none(db, DatasetAsset, "name", "lead_training_data") is None:
                d2 = DatasetAsset(name="lead_training_data", description="Training data for lead scoring", owner="sales-team", tags=["training", "marketing"])
                db.add(d2)
                await db.flush()
                db.add(DatasetVersion(dataset_id=d2.id, version="1.0", type_="training", format_="csv"))

            if await _get_or_none(db, DatasetAsset, "name", "product_faq_dataset") is None:
                d3 = DatasetAsset(name="product_faq_dataset", description="Product FAQ for chatbots", owner="ai-team", tags=["rag", "faq"])
                db.add(d3)
                await db.flush()
                db.add(DatasetVersion(dataset_id=d3.id, version="1.0", type_="rag", format_="json"))

            # ----- Prompts -----
            if await _get_or_none(db, PromptAsset, "name", "sales_email_prompt") is None:
                p1 = PromptAsset(name="sales_email_prompt", description="Outbound sales email", owner="sales-team", tags=["marketing", "email"])
                db.add(p1)
                await db.flush()
                db.add(PromptVersion(
                    prompt_id=p1.id,
                    version="2.0",
                    template="Write a concise sales email for {{industry}} targeting {{role}}. Tone: professional, one CTA.",
                    variables=["industry", "role"],
                    content_kind="inline",
                    inline_content="Write a concise sales email for {{industry}} targeting {{role}}. Tone: professional, one CTA.",
                ))

            if await _get_or_none(db, PromptAsset, "name", "support_summary_prompt") is None:
                p2 = PromptAsset(name="support_summary_prompt", description="Summarize support tickets", owner="support-team", tags=["support"])
                db.add(p2)
                await db.flush()
                db.add(PromptVersion(
                    prompt_id=p2.id,
                    version="1.0",
                    template="Summarize the following support conversation in 3 bullet points. Highlight resolution.",
                    variables=[],
                    content_kind="inline",
                    inline_content="Summarize the following support conversation in 3 bullet points. Highlight resolution.",
                ))

            if await _get_or_none(db, PromptAsset, "name", "risk_assessment_prompt") is None:
                p3 = PromptAsset(name="risk_assessment_prompt", description="Risk classification", owner="risk-team", tags=["finance", "fraud"])
                db.add(p3)
                await db.flush()
                db.add(PromptVersion(
                    prompt_id=p3.id,
                    version="1.0",
                    template="Classify risk level (low/medium/high) for: {{description}}",
                    variables=["description"],
                    content_kind="inline",
                    inline_content="Classify risk level (low/medium/high) for: {{description}}",
                ))

            # ----- Applications (AI services) -----
            if await _get_or_none(db, ApplicationAsset, "name", "fraud-detection-service") is None:
                app1 = ApplicationAsset(
                    name="fraud-detection-service",
                    description="API service for fraud detection inference",
                    owner="risk-team",
                    tags=["finance", "fraud"],
                    task="classification",
                    framework="pytorch",
                    license="internal",
                    status="production",
                )
                db.add(app1)

            # ----- Tools (callable services) -----
            if await _get_or_none(db, ToolAsset, "name", "salesforce_connector") is None:
                t1 = ToolAsset(
                    name="salesforce_connector",
                    description="CRM connector for Salesforce",
                    owner="marketing-team",
                    type_="api",
                    tags=["crm", "marketing"],
                    task="integration",
                    status="production",
                )
                db.add(t1)

            if await _get_or_none(db, ToolAsset, "name", "email_api") is None:
                t2 = ToolAsset(
                    name="email_api",
                    description="Email deliverability API",
                    owner="sales-team",
                    type_="api",
                    tags=["email"],
                    status="experimental",
                )
                db.add(t2)

            # ----- Artifacts -----
            if await _get_or_none(db, ArtifactAsset, "name", "finance-model-weights-v1") is None:
                ar1 = ArtifactAsset(
                    name="finance-model-weights-v1",
                    description="Model weights for finance-risk-model v1.0",
                    owner="risk-team",
                    type_="weights",
                    storage_path="artifacts/models/finance-risk/v1.0/weights.pt",
                    tags=["finance", "model"],
                )
                db.add(ar1)

            await db.commit()
            log.info("AI Asset Hub demo seed completed.")
        except Exception as e:
            log.exception("Demo seed failed (startup continues): %s", e)
            await db.rollback()


async def seed_demo_data() -> None:
    """
    Back-compat entry used by POST /demo/seed and older call sites.

    Always ensures the admin user, then seeds demo assets.
    Lifespan should call ``ensure_admin_user`` + gated ``seed_demo_assets`` instead.
    """
    await ensure_admin_user()
    await seed_demo_assets()
