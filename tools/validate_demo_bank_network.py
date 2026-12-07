#!/usr/bin/env python3
"""Validate synthetic ten-bank topology and customer/loan/LC graph."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def validate(data):
 e=[];bs=data.get("banks",[])
 if data.get("institution_count")!=10 or len(bs)!=10:e.append("exactly 10 additional demo banks are required")
 sh=[b for b in bs if b.get("integration_mode")=="shared_sovereign_api"];ex=[b for b in bs if b.get("integration_mode")=="external_banker_api"]
 if len(sh)!=5 or data.get("shared_sovereign_api_count")!=5:e.append("exactly five shared Sovereign API banks are required")
 if len(ex)!=5 or data.get("external_banker_api_count")!=5:e.append("exactly five external Banker API banks are required")
 ids=[b.get("bank_id") for b in bs];ts=[b.get("tenant_id") for b in bs]
 if len(set(ids))!=10 or len(set(ts))!=10 or None in ts:e.append("bank IDs and tenant IDs must be unique")
 for b in bs:
  if b.get("data_classification")!="SYNTHETIC_DEMO_ONLY":e.append(f"{b.get('bank_id')}: synthetic data marker missing")
  if b.get("writes_enabled") is not False:e.append(f"{b.get('bank_id')}: financial writes must remain disabled")
  if b.get("external_credentials_required") is not False:e.append(f"{b.get('bank_id')}: credentials must not be required")
  for k,n in (("accounts",100),("transactions",200)):
   if b.get("seed_profile",{}).get(k,0)<n:e.append(f"{b.get('bank_id')}: {k} must be >= {n}")
  mode=b.get("integration_mode")
  if mode=="shared_sovereign_api" and b.get("api_base")!=data.get("common_sovereign_api_base"):e.append(f"{b.get('bank_id')}: shared API base mismatch")
  elif mode=="external_banker_api" and not str(b.get("api_base","")).startswith("http://banker-"):e.append(f"{b.get('bank_id')}: external API must use internal mock service")
  elif mode not in ("shared_sovereign_api","external_banker_api"):e.append(f"{b.get('bank_id')}: unknown integration mode")
 forbidden={"password","secret","token","api_key","private_key","client_secret"}
 def walk(v,p="$"):
  if isinstance(v,dict):
   for k,x in v.items():
    if k.lower() in forbidden or k.lower().endswith(("_token","_secret","_password","_api_key","_private_key")):e.append(f"credential field forbidden at {p}.{k}")
    walk(x,f"{p}.{k}")
  elif isinstance(v,list):
   for i,x in enumerate(v):walk(x,f"{p}[{i}]")
 walk(data);return e
def validate_portfolio(p,bank_ids):
 e=[];cs=p.get("customers",[]);loans=p.get("loans",[]);lcs=p.get("letters_of_credit",[])
 if p.get("data_classification")!="SYNTHETIC_DEMO_ONLY":e.append("portfolio synthetic classification missing")
 if len(cs)!=100 or len({c.get("customer_id") for c in cs})!=100:e.append("portfolio must contain 100 unique global customer IDs")
 members={}
 for c in cs:
  cid=c.get("customer_id");entries=c.get("bank_memberships",[]);mids=[x.get("bank_id") for x in entries]
  if c.get("synthetic_marker")!="SYNTHETIC_DEMO_ONLY":e.append(f"{cid}: synthetic marker missing")
  if not mids or len(mids)!=len(set(mids)) or any(x not in bank_ids for x in mids):e.append(f"{cid}: invalid bank membership")
  for x in entries:
   if not x.get("local_customer_ref") or not x.get("accounts"):e.append(f"{cid}: bank-local alias/accounts missing")
  members[cid]=set(mids)
 dist=(sum(len(v)==10 for v in members.values()),sum(1<len(v)<10 for v in members.values()),sum(len(v)==1 for v in members.values()))
 if dist!=(20,50,30):e.append(f"customer distribution mismatch: {dist}")
 for kind,rows,key in (("loan",loans,"loan_id"),("LC",lcs,"lc_id")):
  seen=set()
  for r in rows:
   rid=r.get(key);cid=r.get("customer_id");bid=r.get("bank_id")
   if not rid or rid in seen:e.append(f"{kind}: duplicate/missing ID")
   seen.add(rid)
   if cid not in members or bid not in members.get(cid,set()):e.append(f"{kind} {rid}: bank must be one of customer's memberships")
   if r.get("synthetic_marker")!="SYNTHETIC_DEMO_ONLY":e.append(f"{kind} {rid}: synthetic marker missing")
   if kind=="loan" and r.get("decision_policy")!="HUMAN_REVIEW_REQUIRED":e.append(f"loan {rid}: human decision gate missing")
   if kind=="LC" and r.get("issuance_enabled") is not False:e.append(f"LC {rid}: issuance must be disabled")
 if not loans or not lcs:e.append("portfolio must include loan and LC examples")
 return e
def main():
 try:
  b=json.loads((ROOT/"config/demo_banks.json").read_text());p=json.loads((ROOT/"config/demo_customer_portfolio.json").read_text())
 except Exception as exc:print(f"FAIL: {exc}",file=sys.stderr);return 2
 errors=validate(b)+validate_portfolio(p,{x["bank_id"] for x in b["banks"]})
 if errors:print("\n".join("FAIL: "+x for x in errors),file=sys.stderr);return 1
 print("PASS: 10 banks; 5 shared API; 5 mock Banker API")
 print("PASS: 100 customers; 20 all-bank; 50 multi-bank; 30 single-bank")
 print(f"PASS: {len(p['loans'])} loans and {len(p['letters_of_credit'])} LCs linked only to member banks")
 print("PASS: synthetic-only; human loan review; LC issuance disabled");return 0
if __name__=="__main__":raise SystemExit(main())
