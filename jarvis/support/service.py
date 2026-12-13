"""
Jarvis OS — Customer Support & Sales Operations Service (Theme 8).

Enforces:
- Persisted real records for Customers, Products, Orders, Policy Articles, Tickets, Leads
- Strict cross-customer data isolation (Customer A can NEVER read Customer B's records)
- Evidence-backed policy answers (cites exact PolicyArticle IDs; never fabricates answers)
- Grounded catalog product recommendations & lead qualification
- Durable approval gate for refunds and sensitive account updates
- Human escalation queue & admin analytics dashboard
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select

from jarvis.database import core as db_core
from jarvis.database.models import (
    CustomerProfile,
    OrderRecord,
    PolicyArticle,
    ProductItem,
    SalesLead,
    SupportTicket,
)
from jarvis.security.approvals import approval_service
from jarvis.server.auth import AuthPrincipal


class CustomerSupportService:
    """Permissioned customer support, ticketing, sales & escalation service."""

    async def seed_demo_catalog(self, organization_id: int | None = 1) -> dict[str, Any]:
        """Seed non-sensitive synthetic demo records (idempotent)."""
        async with db_core.AsyncSessionLocal() as db:
            existing_p = await db.execute(select(ProductItem).limit(1))
            if existing_p.scalar_one_or_none() is None:
                db.add_all(
                    [
                        ProductItem(
                            id="prod_pro_01",
                            organization_id=organization_id,
                            sku="JRV-WORK-PRO",
                            name="Jarvis Team Workspace Pro",
                            category="software",
                            description=(
                                "Multi-agent workspace with JWT RBAC, research lab, and analytics."
                            ),
                            price_usd=49.0,
                            in_stock=True,
                            specs={"seats": 10, "sla": "99.9%"},
                        ),
                        ProductItem(
                            id="prod_ent_02",
                            organization_id=organization_id,
                            sku="JRV-ENT-01",
                            name="Jarvis Enterprise Self-Hosted Suite",
                            category="enterprise",
                            description=(
                                "Dedicated self-hosted multi-agent platform with audit "
                                "compliance and SSO."
                            ),
                            price_usd=299.0,
                            in_stock=True,
                            specs={"seats": 100, "sla": "99.95%"},
                        ),
                        ProductItem(
                            id="prod_dev_03",
                            organization_id=organization_id,
                            sku="JRV-DEV-KIT",
                            name="Jarvis Developer Intelligence Add-on",
                            category="developer",
                            description=(
                                "Repository indexing, PR critique, and CI diagnostics add-on."
                            ),
                            price_usd=29.0,
                            in_stock=True,
                            specs={"repos": "unlimited"},
                        ),
                    ]
                )

            existing_pol = await db.execute(select(PolicyArticle).limit(1))
            if existing_pol.scalar_one_or_none() is None:
                db.add_all(
                    [
                        PolicyArticle(
                            id="pol_refund_30d",
                            organization_id=organization_id,
                            category="refunds",
                            title="30-Day Refund Policy",
                            content=(
                                "Customers may request a full refund within 30 days of "
                                "purchase for unused "
                                "or defective plans. All refunds require manager "
                                "approval before execution."
                            ),
                        ),
                        PolicyArticle(
                            id="pol_shipping_sla",
                            organization_id=organization_id,
                            category="orders",
                            title="Order Fulfillment & Activation SLA",
                            content=(
                                "Digital licenses activate within 15 minutes of payment "
                                "confirmation. "
                                "Hardware kits ship within 2 business days with tracking numbers."
                            ),
                        ),
                    ]
                )
            await db.commit()
        return {"seeded": True}

    async def create_customer(
        self,
        *,
        full_name: str,
        email: str,
        user_id: int | None,
        organization_id: int | None,
        tier: str = "standard",
    ) -> dict[str, Any]:
        cid = f"cust_{secrets.token_hex(6)}"
        async with db_core.AsyncSessionLocal() as db:
            c = CustomerProfile(
                id=cid,
                organization_id=organization_id,
                user_id=user_id,
                full_name=full_name,
                email=email,
                tier=tier,
            )
            db.add(c)
            await db.commit()
            return {
                "id": c.id,
                "full_name": c.full_name,
                "email": c.email,
                "tier": c.tier,
                "user_id": c.user_id,
            }

    async def create_order(
        self,
        *,
        customer_id: str,
        items: list[dict[str, Any]],
        total_usd: float,
        organization_id: int | None,
        status: str = "processing",
    ) -> dict[str, Any]:
        oid = f"ord_{secrets.token_hex(6)}"
        async with db_core.AsyncSessionLocal() as db:
            o = OrderRecord(
                id=oid,
                organization_id=organization_id,
                customer_id=customer_id,
                items=items,
                total_usd=total_usd,
                status=status,
                tracking_number=f"TRK-{secrets.token_hex(4).upper()}",
            )
            db.add(o)
            await db.commit()
            return {
                "id": o.id,
                "customer_id": o.customer_id,
                "status": o.status,
                "total_usd": o.total_usd,
                "tracking_number": o.tracking_number,
                "items": o.items,
            }

    async def _verify_customer_access(
        self, db, customer_id: str, principal: AuthPrincipal
    ) -> CustomerProfile:
        cust = await db.get(CustomerProfile, customer_id)
        if cust is None:
            raise KeyError(f"Customer '{customer_id}' not found")
        if principal.role in ("admin", "manager", "employee"):
            if not principal.is_admin and cust.organization_id not in (
                None,
                principal.organization_id,
            ):
                raise PermissionError("Customer belongs to another organization")
            return cust
        if cust.user_id != principal.user_id:
            raise PermissionError(
                "Cross-customer access denied: you may only access your own records"
            )
        return cust

    async def get_customer_orders(
        self, customer_id: str, *, principal: AuthPrincipal
    ) -> list[dict[str, Any]]:
        async with db_core.AsyncSessionLocal() as db:
            await self._verify_customer_access(db, customer_id, principal)
            res = await db.execute(
                select(OrderRecord)
                .where(OrderRecord.customer_id == customer_id)
                .order_by(desc(OrderRecord.created_at))
            )
            return [
                {
                    "id": o.id,
                    "customer_id": o.customer_id,
                    "status": o.status,
                    "items": o.items,
                    "total_usd": o.total_usd,
                    "tracking_number": o.tracking_number,
                    "created_at": o.created_at.isoformat() if o.created_at else None,
                }
                for o in res.scalars().all()
            ]

    async def search_policies_and_products(self, query: str) -> dict[str, Any]:
        q_terms = {w for w in query.lower().split() if len(w) > 2}
        async with db_core.AsyncSessionLocal() as db:
            pol_rows = (await db.execute(select(PolicyArticle))).scalars().all()
            prod_rows = (await db.execute(select(ProductItem))).scalars().all()

        matched_policies = []
        for p in pol_rows:
            hay = f"{p.title} {p.category} {p.content}".lower()
            score = sum(1 for t in q_terms if t in hay)
            if score > 0 or not q_terms:
                matched_policies.append(
                    {
                        "id": p.id,
                        "title": p.title,
                        "category": p.category,
                        "content": p.content,
                        "score": score,
                    }
                )
        matched_policies.sort(key=lambda x: x["score"], reverse=True)

        matched_products = []
        for pr in prod_rows:
            hay = f"{pr.name} {pr.category} {pr.description} {pr.sku}".lower()
            score = sum(1 for t in q_terms if t in hay)
            if score > 0 or not q_terms:
                matched_products.append(
                    {
                        "id": pr.id,
                        "sku": pr.sku,
                        "name": pr.name,
                        "category": pr.category,
                        "description": pr.description,
                        "price_usd": pr.price_usd,
                        "in_stock": pr.in_stock,
                        "score": score,
                    }
                )
        matched_products.sort(key=lambda x: x["score"], reverse=True)
        return {"policies": matched_policies[:5], "products": matched_products[:5]}

    async def handle_support_enquiry(
        self,
        *,
        customer_id: str,
        subject: str,
        message: str,
        principal: AuthPrincipal,
    ) -> dict[str, Any]:
        """Resolve or escalate a customer enquiry using ONLY verified policies and customer's
        own orders."""
        async with db_core.AsyncSessionLocal() as db:
            cust = await self._verify_customer_access(db, customer_id, principal)
            orders_res = await db.execute(
                select(OrderRecord).where(OrderRecord.customer_id == customer_id)
            )
            orders = orders_res.scalars().all()

        kb = await self.search_policies_and_products(f"{subject} {message}")
        low = message.lower()

        needs_refund = "refund" in low or "money back" in low
        approval_id: str | None = None
        if needs_refund:
            rec = await approval_service.create_request(
                user_id=principal.user_id,
                organization_id=cust.organization_id,
                tool_name="support_issue_refund",
                validated_args={
                    "customer_id": customer_id,
                    "subject": subject,
                    "message": message[:300],
                },
                risk_level="high",
                reason="Refund requests require explicit human/manager authorization",
                target_resource=customer_id,
            )
            approval_id = rec.id
            status = "escalated"
            reply = (
                "Your refund request has been logged and escalated for manager "
                f"approval (Approval ID: {approval_id}). "
                + (
                    f"Per policy [{kb['policies'][0]['id']}]: {kb['policies'][0]['content']}"
                    if kb["policies"]
                    else ""
                )
            )
            escalation_summary = (
                f"Refund requested by {cust.full_name} ({cust.email}); approval "
                f"{approval_id} pending."
            )
        elif kb["policies"] or kb["products"] or ("order" in low and orders):
            citations = [p["id"] for p in kb["policies"][:2]]
            parts = []
            if kb["policies"]:
                parts.append(f"Policy [{kb['policies'][0]['id']}]: {kb['policies'][0]['content']}")
            if "order" in low and orders:
                o = orders[0]
                parts.append(
                    f"Latest order {o.id} status is '{o.status}' (total "
                    f"${o.total_usd:.2f}, tracking {o.tracking_number})."
                )
            if kb["products"]:
                parts.append(
                    f"Relevant product: {kb['products'][0]['name']} "
                    f"(${kb['products'][0]['price_usd']:.2f})."
                )
            reply = " ".join(parts)
            status = "resolved"
            escalation_summary = ""
            if citations:
                reply += f" (Citations: {', '.join(citations)})"
        else:
            status = "escalated"
            reply = (
                "This enquiry requires specialist review. A human support agent has been assigned."
            )
            escalation_summary = f"No grounded policy match for enquiry: {subject}"

        ticket_id = f"tkt_{secrets.token_hex(6)}"
        async with db_core.AsyncSessionLocal() as db:
            tkt = SupportTicket(
                id=ticket_id,
                organization_id=cust.organization_id,
                customer_id=customer_id,
                subject=subject,
                status=status,
                priority="high" if status == "escalated" else "medium",
                messages=[
                    {"role": "customer", "content": message, "at": datetime.now(UTC).isoformat()},
                    {
                        "role": "support_agent",
                        "content": reply,
                        "at": datetime.now(UTC).isoformat(),
                    },
                ],
                escalation_summary=escalation_summary,
            )
            db.add(tkt)
            await db.commit()

        return {
            "ticket_id": ticket_id,
            "customer_id": customer_id,
            "status": status,
            "reply": reply,
            "approval_id": approval_id,
            "escalation_summary": escalation_summary,
            "cited_policies": [p["id"] for p in kb["policies"][:3]],
        }

    async def qualify_sales_lead(
        self,
        *,
        contact_name: str,
        contact_email: str,
        company: str,
        enquiry: str,
        principal: AuthPrincipal,
    ) -> dict[str, Any]:
        """Classify lead, recommend ONLY real catalog products, and draft non-deceptive follow-
        up."""
        kb = await self.search_policies_and_products(enquiry)
        low = enquiry.lower()
        score = 0.45
        if any(
            k in low for k in ("enterprise", "team", "seats", "pricing", "self-hosted", "security")
        ):
            score += 0.35
        if any(k in low for k in ("budget", "demo", "buy", "upgrade", "timeline")):
            score += 0.15
        uncertain = any(
            k in low for k in ("custom legal", "compliance waiver", "not sure", "bespoke hardware")
        )
        score = round(max(0.1, min(0.98, score - (0.25 if uncertain else 0.0))), 2)

        if uncertain or score < 0.5:
            qualification = "escalated" if uncertain else "cold"
            status = "escalated" if uncertain else "new"
        elif score >= 0.75:
            qualification = "hot"
            status = "qualified"
        else:
            qualification = "warm"
            status = "qualified"

        recs = [
            {"sku": p["sku"], "name": p["name"], "price_usd": p["price_usd"]}
            for p in kb["products"][:2]
        ]
        rec_text = (
            ", ".join(f"{r['name']} (${r['price_usd']:.0f})" for r in recs)
            or "our standard product catalog"
        )
        follow_up = (
            f"Hi {contact_name}, thank you for contacting us on behalf of "
            f"{company or 'your team'}. "
            f"Based on your enquiry, we recommend reviewing {rec_text}. "
            "Please let us know if you would like to schedule a tailored walkthrough. "
            "(Draft awaiting approval before sending)"
        )

        lead_id = f"lead_{secrets.token_hex(6)}"
        async with db_core.AsyncSessionLocal() as db:
            row = SalesLead(
                id=lead_id,
                organization_id=principal.organization_id,
                contact_name=contact_name,
                contact_email=contact_email,
                company=company,
                enquiry=enquiry,
                qualification=qualification,
                score=score,
                recommended_products=recs,
                follow_up_draft=follow_up,
                status=status,
            )
            db.add(row)
            await db.commit()

        return {
            "lead_id": lead_id,
            "qualification": qualification,
            "score": score,
            "status": status,
            "recommended_products": recs,
            "follow_up_draft": follow_up,
            "requires_approval_to_send": True,
        }

    async def admin_dashboard(self, *, principal: AuthPrincipal) -> dict[str, Any]:
        async with db_core.AsyncSessionLocal() as db:
            t_stmt = select(SupportTicket).order_by(desc(SupportTicket.created_at)).limit(200)
            l_stmt = select(SalesLead).order_by(desc(SalesLead.created_at)).limit(100)
            if not principal.is_admin and principal.organization_id is not None:
                t_stmt = t_stmt.where(SupportTicket.organization_id == principal.organization_id)
                l_stmt = l_stmt.where(SalesLead.organization_id == principal.organization_id)
            tickets = (await db.execute(t_stmt)).scalars().all()
            leads = (await db.execute(l_stmt)).scalars().all()

        return {
            "ticket_counts": {
                "resolved": sum(1 for t in tickets if t.status == "resolved"),
                "pending": sum(1 for t in tickets if t.status in ("open", "pending")),
                "unresolved": sum(1 for t in tickets if t.status == "unresolved"),
                "escalated": sum(1 for t in tickets if t.status == "escalated"),
                "total": len(tickets),
            },
            "lead_counts": {
                "hot": sum(1 for lead in leads if lead.qualification == "hot"),
                "warm": sum(1 for lead in leads if lead.qualification == "warm"),
                "cold": sum(1 for lead in leads if lead.qualification == "cold"),
                "escalated": sum(1 for lead in leads if lead.qualification == "escalated"),
                "total": len(leads),
            },
            "tickets": [
                {
                    "id": t.id,
                    "customer_id": t.customer_id,
                    "subject": t.subject,
                    "status": t.status,
                    "priority": t.priority,
                    "escalation_summary": t.escalation_summary,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in tickets[:30]
            ],
            "leads": [
                {
                    "id": lead.id,
                    "contact_name": lead.contact_name,
                    "company": lead.company,
                    "qualification": lead.qualification,
                    "score": lead.score,
                    "status": lead.status,
                    "recommended_products": lead.recommended_products,
                }
                for lead in leads[:30]
            ],
        }


support_service = CustomerSupportService()
