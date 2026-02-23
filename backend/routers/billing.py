from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session
from database import get_main_db
import main_models
import os
import json
from pydantic import BaseModel

try:
    import razorpay as razorpay_lib
except ImportError:
    razorpay_lib = None

router = APIRouter(prefix="/billing", tags=["billing"])

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET")

client = None
if razorpay_lib and RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET:
    client = razorpay_lib.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

def check_razorpay_config():
    return client is not None

class CheckoutRequest(BaseModel):
    plan: str # pro, enterprise, mock_pro
    tenant_id: str

@router.post("/create-checkout-session") # Kept same name for frontend compatibility
async def create_razorpay_order(req: CheckoutRequest, db: Session = Depends(get_main_db)):
    # 1. Get Organization
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == req.tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # MOCK MODE Handling
    if req.plan == "mock_pro":
        org.subscription_plan = "pro"
        org.subscription_status = "active"
        db.commit()
        return {"mock": True}

    if not check_razorpay_config():
        raise HTTPException(status_code=400, detail="Razorpay is not configured. Please add RAZORPAY_KEY_ID to your .env or use Mock mode.")

    # 2. Define Amounts (in paise)
    price_map = {
        "pro": 2900, # ₹29.00
        "enterprise": 9900, # ₹99.00
    }
    
    amount = price_map.get(req.plan)
    if not amount:
        raise HTTPException(status_code=400, detail="Invalid plan")

    try:
        # 3. Create Razorpay Order
        data = {
            "amount": amount * 100, # paise
            "currency": "INR",
            "receipt": f"receipt_{org.tenant_id}_{req.plan}",
            "notes": {
                "tenant_id": org.tenant_id,
                "plan": req.plan
            }
        }
        order = client.order.create(data=data)
        
        return {
            "order_id": order['id'],
            "amount": order['amount'],
            "currency": order['currency'],
            "key": RAZORPAY_KEY_ID,
            "org_name": org.name
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/webhook")
async def razorpay_webhook(request: Request, x_razorpay_signature: str = Header(None), db: Session = Depends(get_main_db)):
    payload = await request.body()
    
    if not RAZORPAY_WEBHOOK_SECRET:
         return {"status": "ignored", "reason": "No webhook secret configured"}

    try:
        # Verify Webhook Signature
        client.utility.verify_webhook_signature(payload.decode(), x_razorpay_signature, RAZORPAY_WEBHOOK_SECRET)
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid signature")

    event_data = json.loads(payload)
    event = event_data.get('event')

    # Handle Payment Captured
    if event == 'payment.captured' or event == 'order.paid':
        notes = event_data['payload']['payment']['entity'].get('notes', {})
        # Note: Depending on event structure, notes might be in order entity
        if not notes:
            # Try to get from order
             order_id = event_data['payload']['payment']['entity'].get('order_id')
             if order_id:
                  order_entity = client.order.fetch(order_id)
                  notes = order_entity.get('notes', {})

        tenant_id = notes.get('tenant_id')
        plan = notes.get('plan')

        if tenant_id:
            org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == tenant_id).first()
            if org:
                org.subscription_status = "active"
                org.subscription_plan = plan or "pro"
                db.commit()

    return {"status": "success"}

@router.get("/status/{tenant_id}")
def get_billing_status(tenant_id: str, db: Session = Depends(get_main_db)):
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
        
    return {
        "plan": org.subscription_plan,
        "status": org.subscription_status,
        "expiry": org.subscription_expiry
    }
