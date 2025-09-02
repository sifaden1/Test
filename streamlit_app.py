
import streamlit as st
import httpx
import pandas as pd
from datetime import date

st.set_page_config(page_title="Auto Import Profit — VIN → Profit", page_icon="🚗", layout="wide")
st.title("🚗 منظومة سيارات: من VIN إلى الربح")

# --- Session state init ---
if "costs" not in st.session_state:
    st.session_state.costs = []  # list of dict: {type, amount, currency, note}

if "vin_data" not in st.session_state:
    st.session_state.vin_data = {}

# --- Sidebar: target margin ---
with st.sidebar:
    st.header("⚙️ إعدادات")
    target_margin = st.number_input("هامش مستهدف (%)", min_value=0.0, max_value=90.0, value=20.0, step=1.0) / 100.0
    st.markdown("---")
    st.caption("النظام يعرض أسعار وروابط مفيدة بالأسفل.")

# --- VIN and basic info ---
st.subheader("1) رقم الهيكل (VIN) وجلب المواصفات")
col1, col2, col3 = st.columns([3,2,2])
with col1:
    vin = st.text_input("رقم الهيكل VIN", value=st.session_state.vin_data.get("vin",""), max_chars=20, placeholder="مثال: 1HGCM82633A004352")
with col2:
    lot_number = st.text_input("رقم اللوت (اختياري)", value=st.session_state.vin_data.get("lot",""))
with col3:
    auction_house = st.selectbox("دار المزاد", ["", "Copart", "IAAI", "Other"], index=0)

def vpic_decode(vin: str):
    if not vin: 
        return {}
    url = f"https://vpic.nhtsa.dot.gov/api/vehicles/decodevinvalues/{vin}?format=json"
    with httpx.Client(timeout=20) as client:
        r = client.get(url)
    if r.status_code != 200:
        st.error("فشل الاتصال بخدمة vPIC.")
        return {}
    data = r.json()["Results"][0]
    out = {
        "Make": data.get("Make") or None,
        "Model": data.get("Model") or None,
        "ModelYear": data.get("ModelYear") or None,
        "FuelType": data.get("FuelTypePrimary") or None,
        "Engine": data.get("EngineModel") or data.get("EngineConfiguration") or None,
    }
    return out

if st.button("🔎 جلب مواصفات VIN"):
    info = vpic_decode(vin.strip())
    st.session_state.vin_data = {"vin": vin.strip(), "lot": lot_number.strip(), "auction": auction_house, **info}

if st.session_state.vin_data:
    st.success("تم جلب المواصفات:")
    st.json(st.session_state.vin_data)
    if vin.strip():
        st.markdown("**روابط مفيدة:**")
        bid_link = f"https://bid.cars/search?q={vin.strip()}"
        google_link = f"https://www.google.com/search?q={vin.strip()}"
        cols = st.columns(3)
        cols[0].link_button("🔗 bid.cars (صور/نتائج)", bid_link)
        cols[1].link_button("🔗 بحث Google بالـVIN", google_link)
        if auction_house == "Copart":
            cols[2].link_button("🔗 Copart بحث", f"https://www.copart.com/lotSearchResults/?free=true&query={vin.strip()}")
        elif auction_house == "IAAI":
            cols[2].link_button("🔗 IAAI بحث", f"https://www.iaai.com/Search?searchCriteria={vin.strip()}")
        else:
            cols[2].link_button("🔗 Copart بحث", f"https://www.copart.com/lotSearchResults/?free=true&query={vin.strip()}")

st.markdown("---")

# --- Financial inputs ---
st.subheader("2) المدخلات المالية لكل سيارة")

c1, c2, c3, c4 = st.columns(4)
with c1:
    fx = st.number_input("سعر الصرف (دينار لكل دولار)", min_value=0.0, value=4.80, step=0.01, format="%.2f")
with c2:
    purchase_usd = st.number_input("سعر الشراء (USD)", min_value=0.0, value=0.0, step=100.0)
with c3:
    purchase_date = st.date_input("تاريخ الشراء", value=date.today())
with c4:
    sold_date = st.date_input("تاريخ البيع (اختياري)", value=None, format="YYYY-MM-DD", help="اتركه فارغًا إذا لم تُبع بعد")

st.write("**أضف أسطر المصاريف (USD أو LYD):**")
ec1, ec2, ec3, ec4 = st.columns([2,2,1,2])
with ec1:
    cost_type = st.text_input("نوع المصروف", placeholder="auction_fee, shipping, customs, repairs ...")
with ec2:
    cost_amount = st.number_input("المبلغ", min_value=0.0, value=0.0, step=50.0)
with ec3:
    cost_currency = st.selectbox("العملة", ["USD", "LYD"])
with ec4:
    cost_note = st.text_input("ملاحظة (اختياري)", placeholder="تفاصيل المصروف")

if st.button("➕ إضافة المصروف"):
    if cost_amount > 0:
        st.session_state.costs.append({
            "type": cost_type or "misc",
            "amount": cost_amount,
            "currency": cost_currency,
            "note": cost_note
        })
    else:
        st.warning("أدخل مبلغًا أكبر من صفر.")

if st.session_state.costs:
    st.write("**المصاريف المُضافة:**")
    st.dataframe(pd.DataFrame(st.session_state.costs))

if st.button("🗑️ حذف آخر مصروف") and st.session_state.costs:
    st.session_state.costs.pop()

st.markdown("---")
st.subheader("3) التسعير/البيع")

rc1, rc2, rc3 = st.columns(3)
with rc1:
    mode = st.radio("نوع السعر", ["سعر مطلوب (Ask)", "سعر بيع (Sold)"], index=0, horizontal=True)
with rc2:
    revenue_val = st.number_input("المبلغ", min_value=0.0, value=0.0, step=100.0)
with rc3:
    revenue_currency = st.selectbox("عملة المبلغ", ["LYD", "USD"], index=0)

# --- Calculations ---
def to_usd(amount, currency, fx):
    if currency == "USD":
        return amount
    if currency == "LYD":
        return amount / fx if fx else 0.0
    return 0.0

def to_lyd(amount, currency, fx):
    if currency == "LYD":
        return amount
    if currency == "USD":
        return amount * fx if fx else 0.0
    return 0.0

# totals
costs_usd = sum(to_usd(c["amount"], c["currency"], fx) for c in st.session_state.costs)
costs_lyd = sum(to_lyd(c["amount"], c["currency"], fx) for c in st.session_state.costs)

total_cost_lyd = (purchase_usd + costs_usd) * fx + costs_lyd

# revenue handling
revenue_lyd = to_lyd(revenue_val, revenue_currency, fx) if revenue_val else None

profit_lyd = (revenue_lyd - total_cost_lyd) if revenue_lyd is not None else None
margin_pct = (profit_lyd / revenue_lyd * 100.0) if (profit_lyd is not None and revenue_lyd) else None
roi_pct = (profit_lyd / total_cost_lyd * 100.0) if (profit_lyd is not None and total_cost_lyd) else None
breakeven_lyd = total_cost_lyd
target_price_lyd = total_cost_lyd / (1 - target_margin) if target_margin < 1 else None

# days in inventory
days_in_inventory = None
if purchase_date:
    end_d = sold_date or date.today()
    days_in_inventory = (end_d - purchase_date).days

st.markdown("---")
st.subheader("4) النتائج")

m1, m2, m3, m4 = st.columns(4)
m1.metric("إجمالي التكلفة (LYD)", f"{total_cost_lyd:,.0f}")
m2.metric("الإيراد (LYD)", f"{revenue_lyd:,.0f}" if revenue_lyd is not None else "—")
m3.metric("الربح (LYD)", f"{profit_lyd:,.0f}" if profit_lyd is not None else "—")
m4.metric("أيام في المخزون", days_in_inventory if days_in_inventory is not None else "—")

mm1, mm2, mm3 = st.columns(3)
mm1.metric("الهامش %", f"{margin_pct:.2f}%" if margin_pct is not None else "—")
mm2.metric("ROI %", f"{roi_pct:.2f}%" if roi_pct is not None else "—")
mm3.metric("سعر مستهدف (LYD)", f"{target_price_lyd:,.0f}" if target_price_lyd is not None else "—")

# summary table
summary = {
    "FX (LYD/USD)": [fx],
    "Purchase USD": [purchase_usd],
    "Costs USD (calc)": [round(costs_usd,2)],
    "Costs LYD (calc)": [round(costs_lyd,2)],
    "Total Cost LYD": [round(total_cost_lyd,2)],
    "Revenue LYD": [round(revenue_lyd,2) if revenue_lyd is not None else None],
    "Profit LYD": [round(profit_lyd,2) if profit_lyd is not None else None],
    "Margin %": [round(margin_pct,2) if margin_pct is not None else None],
    "ROI %": [round(roi_pct,2) if roi_pct is not None else None],
    "Breakeven LYD": [round(breakeven_lyd,2)],
    f"Target Price ({int(target_margin*100)}%)": [round(target_price_lyd,2) if target_price_lyd is not None else None],
    "Days in inventory": [days_in_inventory]
}
st.dataframe(pd.DataFrame(summary))

st.caption("💡 ملاحظة: إدخل التكاليف بالعملة الفعلية (USD/LYD) وسيتم التحويل تلقائيًا حسب سعر الصرف. لو أدخلت مبلغ الإيراد بالدولار، اختر عملته USD.")
