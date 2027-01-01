"""Original a97b35e intent detector, retained solely for reproducible live comparison."""
import json, re
from typing import Optional
from app import SCHEMA, METRIC_RULES, call_groq, validate_query
from pydantic import BaseModel, Field
from typing import List
class ClarificationOption(BaseModel):
    label: str
    description: str
    sql: str

class IntentAnalysis(BaseModel):
    is_ambiguous: bool
    is_unanswerable: bool = False
    unanswerable_message: Optional[str] = None
    question: Optional[str] = None
    options: List[ClarificationOption] = Field(default_factory=list)

def analyze_intent(q: str, is_retry: bool = False, context: Optional[str] = None) -> IntentAnalysis:
    question_context = f"Previous analysis: {context}\nFollow-up question: {q}" if context else q
    prompt = (
        f"Analyze this e-commerce analytics question for table digital_store_sales.\n"
        f"{SCHEMA}\n{METRIC_RULES}\n\n"
        f"Classify into exactly ONE of 3 categories:\n"
        f"1. Unanswerable: Query requires fields not in schema (e.g. age, profit, discount, cost, rating, reviews, customer name, phone).\n"
        f"   Set is_unanswerable=true, is_ambiguous=false, unanswerable_message=\"That information isn't in the dataset. Available columns: customer_city, customer_state, product_category_name, price, freight_value, payment_value, payment_type, payment_installments, order_status, order_purchase_timestamp, year_of_purchase.\", question=null, options=[]\n"
        f"2. Ambiguous: Query has multiple metric interpretations or ambiguity keywords ('revenue', 'sales', 'best', 'most selling' [units vs revenue vs orders], 'top customers'; time: 'recent', 'last year' without year; entity: 'customers').\n"
        f"   Always classify queries containing 'revenue', 'sales', 'best', or 'most selling' (e.g. 'Show me the most selling product') as Ambiguous.\n"
        f"   Set is_ambiguous=true, is_unanswerable=false, question=\"real clarification question addressing ambiguity (never echo user query)\", options=[2 to 4 items with a concise metric label (e.g. Item revenue, Orders, Units sold), description, sql]. Never use generic labels like Option 1.\n"
        f"   Each option's sql must be valid PostgreSQL SELECT on digital_store_sales (defaulting to LIMIT 10 for most selling product).\n"
        f"3. Clear: Specific unambiguous metric and dimension (e.g. 'Top 5 cities by order count', 'Total orders delivered', 'Orders per year').\n"
        f"   Set is_ambiguous=false, is_unanswerable=false, question=null, options=[]\n\n"
        f"Question: '{question_context}'\n"
        f"Return JSON: {{\"is_ambiguous\": bool, \"is_unanswerable\": bool, \"unanswerable_message\": str or null, \"question\": str or null, \"options\": [{{\"label\": str, \"description\": str, \"sql\": str}}]}}"
    )
    try:
        res = call_groq([{"role": "user", "content": prompt}], json_mode=True)
        data = json.loads(res.choices[0].message.content)
        analysis = IntentAnalysis(**data)
        if analysis.is_ambiguous and analysis.options:
            valid_opts = []
            for opt in analysis.options:
                is_valid, _, safe_sql = validate_query(opt.sql)
                if is_valid:
                    opt.sql = safe_sql
                    if re.fullmatch(r"option\s*\d+", opt.label.strip(), flags=re.IGNORECASE):
                        opt.label = re.split(r"\s+[–—-]\s+", opt.description.strip(), maxsplit=1)[0][:60]
                    valid_opts.append(opt)
            if len(valid_opts) >= 2:
                analysis.options = valid_opts
                return analysis
            elif not is_retry:
                return analyze_intent(q, is_retry=True)
            else:
                analysis.options = []
                analysis.is_ambiguous = False
                analysis.unanswerable_message = "Failed to generate valid clarification options."
        return analysis
    except Exception:
        return IntentAnalysis(is_ambiguous=False)

def generate_sql(q: str, context: Optional[str] = None) -> str:
    question_context = f"Previous analysis: {context}\nFollow-up question: {q}" if context else q
    base_prompt = (
        "Generate exactly one PostgreSQL SELECT statement for the approved table digital_store_sales. "
        "Use only columns in the schema. Do not include commentary, Markdown, examples, or a semicolon. "
        "Count orders with COUNT(DISTINCT order_id). Return a JSON object with one string property named sql.\n"
        f"{SCHEMA}\n{METRIC_RULES}\nQuestion: {question_context}"
    )
    validation_error = "No SQL was returned."
    for attempt in range(2):
        prompt = base_prompt if attempt == 0 else (
            f"{base_prompt}\nThe previous response was invalid: {validation_error} "
            "Return only a corrected JSON object containing one approved SELECT query."
        )
        response = call_groq([
            {"role": "system", "content": "You generate safe, schema-grounded PostgreSQL. Follow the requested JSON format exactly."},
            {"role": "user", "content": prompt}
        ], json_mode=True)
        try:
            sql = json.loads(response.choices[0].message.content).get("sql", "").strip()
        except (json.JSONDecodeError, AttributeError, TypeError):
            sql = ""
        if sql:
            is_valid, validation_error, safe_sql = validate_query(sql)
            if is_valid:
                return safe_sql
    raise RuntimeError(f"Could not generate a safe query: {validation_error}")
