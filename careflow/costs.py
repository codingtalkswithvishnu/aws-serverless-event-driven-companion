"""Quantity × supplied unit-rate worksheet, never a live AWS pricing quote."""
from decimal import Decimal,InvalidOperation


def number(value):
    try:result=Decimal(str(value))
    except InvalidOperation as exc:raise ValueError("invalid quantity or rate") from exc
    if not result.is_finite() or result<0:raise ValueError("quantity and rates must be finite and nonnegative")
    return result


def estimate(quantities,rates):
    if not rates.get("currency") or not rates.get("basis"):raise ValueError("currency and rate basis required")
    lines=[];total=Decimal(0)
    for name,quantity in quantities["items"].items():
        rate=rates["items"].get(name)
        if rate is None:raise ValueError("missing rate: "+name)
        if quantity["unit"]!=rate["unit"]:raise ValueError("incompatible units: "+name)
        per=number(rate["per"])
        if per==0:raise ValueError("rate denominator must be positive")
        cost=number(quantity["quantity"])*number(rate["price"])/per
        total+=cost;lines.append({"name":name,"quantity":str(number(quantity["quantity"])),"unit":quantity["unit"],"cost":str(cost)})
    return {"currency":rates["currency"],"rateBasis":rates["basis"],"scenario":quantities["description"],"lines":lines,"total":str(total),
            "scope":"Only listed quantities; account terms, omissions and rate accuracy require review"}
