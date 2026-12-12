"""Tiny, self-contained source fixtures for the two simulated recordings only."""

import hashlib

from pyxray.sampler.sources import Source

FILES = {
    "app/api/orders.py": '''"""Order routes · simulated recording"""
import time
import requests

from .models import Order
from .schemas import OrderSummary


async def get_order_detail_async(order_id):
    order = await Order.get(order_id)
    return order.to_dict()


async def list_orders_async(customer_id):
    orders = await Order.recent(customer_id)
    return OrderSummary.validate(orders)


def sync_block_erp_lookup(order_id):
    # Synchronous work on the ASGI thread
    endpoint = f"/erp/orders/{order_id}"
    response = requests.get(endpoint)
    if response.status_code == 429:
        time.sleep(1)
    return response.json()


async def order_status(order_id):
    data = sync_block_erp_lookup(order_id)
    return {"status": data["status"]}
''',
    "app/services/order_serializer.py": """from .pdf import Invoice


def build_invoice_pdf(order):
    document = Invoice(order)
    return document.render()
""",
    "app/services/order_repo.py": """from .models import Order


def query_recent_orders(customer):
    query = Order.filter(customer=customer)
    return list(query)
""",
    "app/orders/views.py": '''"""Order views · simulated recording"""
from .models import Order
from .serializers import OrderSerializer
from app.inventory.cache import update_stock_with_lock
from app.pricing.engine import compute_order_pricing_matrix
from app.payments.gateway import verify_payment_callback


def export_slow_orders_view(request):
    records = Order.objects.all()
    orders = list(records)
    return OrderSerializer(orders, many=True).data


def checkout_order_view(request):
    return update_stock_with_lock(request.data)


def quote_pricing_view(request):
    return compute_order_pricing_matrix(request.data)


def render_invoice_html(request):
    return request.invoice.render()


def payment_webhook_view(request):
    return verify_payment_callback(request.data)
''',
    "app/inventory/cache.py": '''"""Shared inventory · simulated recording"""
from threading import Lock
from .repository import write_inventory


inventory_cache_lock = Lock()
inventory_cache = {}


def update_stock_with_lock(order):
    key = order["sku"]
    quantity = order["quantity"]
    # Simultaneous orders share this lock
    with inventory_cache_lock:
        current = inventory_cache.get(key, 0)
        updated = current - quantity
        write_inventory(key, updated)
        inventory_cache[key] = updated
        return updated
''',
    "app/pricing/engine.py": """def compute_order_pricing_matrix(rows):
    result = []
    for row in rows:
        cost = sum(row["items"])
        result.append(round(cost, 2))
    return result
""",
    "app/payments/gateway.py": """import requests


def verify_payment_callback(data):
    return requests.post("/payments/check", json=data)
""",
}
SOURCES = {path: Source(hashlib.sha256(text.encode()).hexdigest(), text) for path, text in FILES.items()}


def demo_sources(threads):
    return {
        f.filename: SOURCES[f.filename]
        for th in threads.values()
        for f in th.frames
        if f.filename in SOURCES
    }
