"""Jarvis OS — Customer Support & Sales Operations API Routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jarvis.server.auth import AuthPrincipal, get_current_principal, require_roles
from jarvis.support.service import support_service

router = APIRouter(prefix="/support", tags=["Customer Operations"])


class CreateCustomerRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=4, max_length=160)
    tier: str = "standard"


class CreateOrderRequest(BaseModel):
    customer_id: str
    items: list[dict[str, Any]]
    total_usd: float = Field(..., ge=0.0)


class SupportEnquiryRequest(BaseModel):
    customer_id: str
    subject: str = Field(..., min_length=2, max_length=240)
    message: str = Field(..., min_length=2, max_length=4000)


class LeadEnquiryRequest(BaseModel):
    contact_name: str = Field(..., min_length=2, max_length=160)
    contact_email: str = Field(..., min_length=4, max_length=160)
    company: str = ""
    enquiry: str = Field(..., min_length=5, max_length=4000)


@router.post("/seed-demo")
async def seed_demo(principal: AuthPrincipal = Depends(require_roles("admin", "manager", "demo"))):
    return await support_service.seed_demo_catalog(organization_id=principal.organization_id or 1)


@router.get("/catalog")
async def search_catalog(
    query: str = "", principal: AuthPrincipal = Depends(get_current_principal)
):
    return await support_service.search_policies_and_products(query)


@router.post("/customers")
async def create_customer(
    body: CreateCustomerRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return await support_service.create_customer(
        full_name=body.full_name,
        email=body.email,
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        tier=body.tier,
    )


@router.post("/orders")
async def create_order(
    body: CreateOrderRequest,
    principal: AuthPrincipal = Depends(require_roles("admin", "manager", "employee", "user")),
):
    return await support_service.create_order(
        customer_id=body.customer_id,
        items=body.items,
        total_usd=body.total_usd,
        organization_id=principal.organization_id,
    )


@router.get("/customers/{customer_id}/orders")
async def get_orders(
    customer_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    try:
        orders = await support_service.get_customer_orders(customer_id, principal=principal)
        return {"count": len(orders), "orders": orders}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/enquiries")
async def submit_enquiry(
    body: SupportEnquiryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    try:
        return await support_service.handle_support_enquiry(
            customer_id=body.customer_id,
            subject=body.subject,
            message=body.message,
            principal=principal,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/leads")
async def qualify_lead(
    body: LeadEnquiryRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return await support_service.qualify_sales_lead(
        contact_name=body.contact_name,
        contact_email=body.contact_email,
        company=body.company,
        enquiry=body.enquiry,
        principal=principal,
    )


@router.get("/dashboard")
async def support_dashboard(
    principal: AuthPrincipal = Depends(require_roles("employee", "manager", "admin")),
):
    return await support_service.admin_dashboard(principal=principal)
