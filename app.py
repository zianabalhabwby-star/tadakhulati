import io, re
import pandas as pd, streamlit as st
from itertools import combinations
from google import genai
from gtts import gTTS

st.set_page_config(page_title="تداخلاتي", page_icon="💊")
st.markdown("<style>.stApp{direction:rtl;background:linear-gradient(180deg,#FFE4F0,#DCEEFF)}</style>", unsafe_allow_html=True)
st.title("💊 تداخلاتي")
st.caption("فاحص التداخلات الدوائية")

sheet_id = "1MzsYnkysJ3pYkVJFlAtFqRhAlazs7iK6rZnwzUltCl4"
food_gid = "PUT_GID_HERE"

@st.cache_data(ttl=600)
def load(gid):
    return pd.read_csv(f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}")

def clean(raw, cols):
    raw = raw.dropna(subset=cols)
    if "verified" not in raw.columns: return raw.iloc[0:0].copy()
    raw = raw[raw["verified"].astype(str).str.strip().str.lower() == "yes"].copy()
    for c in cols: raw[c] = raw[c].astype(str).str.strip()
    return raw

df = clean(load("0"), ["drug1", "drug2", "severity"])
try: food = clean(load(food_gid), ["drug", "food", "severity"])
except Exception: food = pd.DataFrame(columns=["drug", "food", "severity", "effect", "recommendation"])

client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
order = {"Danger": 0, "Caution": 1, "Safe": 2}
icons = {"Danger": "🔴", "Caution": "🟡", "Safe": "🟢"}
drugs = sorted(set(df["drug1"]).union(set(df["drug2"])).union(set(food["drug"])))
note = "\n\n⚠️ للتوعية والتعليم فقط، ولا يغني عن استشارة الطبيب أو الصيدلاني."
rules = "انت مساعد لتطبيق تداخلات دوائية لطلبة صيدلة. جاوب بالعربي بلهجة مبسطة وبشكل مختصر. اعتمد فقط على البيانات التالية ولا تضف أي معلومة طبية من عندك، ولا تعطي جرعات ولا تشخص. السطور اللي تبدأ بـ [FOOD] هي تداخلات دواء مع طعام. اذا السؤال ما تغطيه البيانات كول: ما لكيت معلومة بالقاعدة عن هذا السؤال، راجعي الصيدلاني أو الطبيب.\n\nالبيانات:\n"

def by_severity(d): return d.assign(o=d["severity"].map(order).fillna(3)).sort_values("o")
def line(r): return "**" + icons.get(r["severity"], "⚪") + " " + r["drug1"] + " + " + r["drug2"] + " → " + r["severity"] + "**\n\n- Effect: " + str(r["effect"]) + "\n- Symptoms: " + str(r["symptoms"]) + "\n- Recommendation: " + str(r["recommendation"])
def food_line(r): return "**" + icons.get(r["severity"], "⚪") + " " + r["drug"] + " + " + r["food"] + "**\n\n- Effect: " + str(r["effect"]) + "\n- Recommendation: " + str(r["recommendation"])
def find(a, b): return next((r for _, r in df.iterrows() if {r["drug1"].lower(), r["drug2"].lower()} == {a.lower(), b.lower()}), None)
def find_all(chosen): return sorted([r for r in (find(a, b) for a, b in combinations(chosen, 2)) if r is not None], key=lambda r: order.get(r["severity"], 3))
def report(chosen): return "اختاري دوائين على الأقل" if len(chosen) < 2 else ("\n\n---\n\n".join(line(r) for r in find_all(chosen)) or "ما لكيت تداخل مسجل بين هذي الأدوية (وهذا لا يعني إنها آمنة!)")
def food_for(names): return by_severity(food[food["drug"].str.lower().isin([n.lower() for n in names])])
def food_block(d): return "" if len(d) == 0 else "\n\n### 🍽️ التداخل مع الطعام\n\n" + "\n\n---\n\n".join(food_line(r) for _, r in d.iterrows())

def search_report(q):
    q = q.strip().lower()
    m = by_severity(df[df["drug1"].str.lower().str.contains(q, regex=False) | df["drug2"].str.lower().str.contains(q, regex=False)])
    f = by_severity(food[food["drug"].str.lower().str.contains(q, regex=False)])
    out = ("### 💊 التداخلات مع أدوية ثانية\n\n" + "\n\n---\n\n".join(line(r) for _, r in m.iterrows())) if len(m) > 0 else ""
    return (out + food_block(f)) or "ما لكيت شي بهذا الاسم بالقاعدة المراجَعة."

def context():
    a = [str(r["drug1"]) + " + " + str(r["drug2"]) + " | " + str(r["severity"]) + " | " + str(r["effect"]) + " | " + str(r["symptoms"]) + " | " + str(r["recommendation"]) for _, r in df.iterrows()]
    b = ["[FOOD] " + str(r["drug"]) + " + " + str(r["food"]) + " | " + str(r["severity"]) + " | " + str(r["effect"]) + " | " + str(r["recommendation"]) for _, r in food.iterrows()]
    return "\n".join(a + b)

def ask(q):
    if not q.strip(): return "اكتبي سؤالج أول"
    if len(df) == 0: return "ماكو تداخلات مراجعة بالقاعدة هسه."
    try: return client.models.generate_content(model="gemini-3.8-flash", contents=rules + context() + "\n\nالسؤال: " + q).text
    except Exception as e: return "تعذر الجواب: " + str(e)[:200]

def speak(text):
    try:
        buf = io.BytesIO()
        gTTS(text=re.sub(r"[*#_`>|-]", " ", text)[:1200], lang="ar").write_to_fp(buf)
        return buf.getvalue()
    except Exception: return None

def bad(t): return t.startswith(("تعذر", "ماكو", "اكتبي"))

def voice(box, question, key):
    if box.button("🔊 اشرحي بالصوت", key=key):
        txt = ask(question)
        box.markdown(txt + note)
        a = None if bad(txt) else speak(txt)
        if a: box.audio(a, format="audio/mp3")
        elif not bad(txt): box.warning("تعذر توليد الصوت")

tab1, tab2, tab3 = st.tabs(["فحص التداخلات", "ابحثي عن دواء", "اسألي"])
chosen = tab1.multiselect("اختاري الأدوية (2 أو أكثر)", drugs)
tab1.markdown(report(chosen) + food_block(food_for(chosen)) + note)
if len(chosen) >= 2: voice(tab1, "اشرح التداخلات بين هذي الأدوية: " + ", ".join(chosen), "v1")
q2 = tab2.text_input("اكتبي اسم الدواء (بالإنجليزي)")
tab2.markdown((search_report(q2) + note) if q2.strip() else "اكتبي اسم دواء حتى أبحثلج.")
if q2.strip(): voice(tab2, "اشرح تداخلات دواء " + q2 + " مع الأدوية والأكل", "v2")
q = tab3.text_area("اسألي عن التداخلات الدوائية أو الأكل")
want = tab3.checkbox("🔊 اقرأ الجواب بالصوت")
go = tab3.button("اسألي")
if go:
    ans = ask(q)
    tab3.markdown(ans + note)
    a = speak(ans) if (want and not bad(ans)) else None
    if a: tab3.audio(a, format="audio/mp3")
st.caption("التداخلات المراجَعة: " + str(len(df)) + " | مع الطعام: " + str(len(food)))
