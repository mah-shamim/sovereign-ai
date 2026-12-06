"""Public directory metadata, not authenticated provider integrations."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Literal

Readiness = Literal["contract_required", "public_docs_sandbox", "rail_participant_only"]

@dataclass(frozen=True)
class Institution:
    code: str
    name: str
    category: str
    readiness: Readiness = "contract_required"
    notes: str = "No verified provider-specific API contract or credentials bundled."

# Bangladesh Bank Scheduled Banks Statistics, April-June 2026.
_BANKS = (
("agrani","Agrani Bank PLC","state_owned"),("janata","Janata Bank PLC","state_owned"),
("rupali","Rupali Bank PLC","state_owned"),("sonali","Sonali Bank PLC","state_owned"),
("basic","BASIC Bank PLC","state_owned"),("bdbl","Bangladesh Development Bank PLC","state_owned"),
("bkb","Bangladesh Krishi Bank","specialised"),("rakub","Rajshahi Krishi Unnayan Bank","specialised"),
("probashi_kallyan","Probashi Kallyan Bank","specialised"),
("standard_chartered","Standard Chartered Bank","foreign"),("sbi","State Bank of India","foreign"),
("habib","Habib Bank Ltd.","foreign"),("citi","Citi Bank, N.A.","foreign"),
("cb_cel","Commercial Bank of Ceylon Ltd.","foreign"),("nbp","National Bank of Pakistan","foreign"),
("woori","Woori Bank","foreign"),("hsbc","The Hong Kong & Shanghai Banking Corporation Ltd.","foreign"),
("bank_alfalah","Bank Al-Falah Ltd.","foreign"),
("ab","AB Bank PLC.","private"),("national","National Bank PLC.","private"),
("city","City Bank PLC.","private"),("ific","IFIC Bank PLC.","private"),
("ucb","United Commercial Bank PLC.","private"),("pubali","Pubali Bank PLC.","private"),
("uttara","Uttara Bank PLC.","private"),("ebl","Eastern Bank PLC.","private"),
("ncc","National Credit and Commerce Bank PLC.","private"),("prime","Prime Bank PLC.","private"),
("southeast","Southeast Bank PLC.","private"),("dhaka","Dhaka Bank PLC.","private"),
("dbbl","Dutch-Bangla Bank PLC.","private"),("mercantile","Mercantile Bank PLC.","private"),
("one","One Bank PLC.","private"),("bcbl","Bangladesh Commerce Bank Ltd.","private"),
("mtb","Mutual Trust Bank PLC.","private"),("premier","Premier Bank PLC.","private"),
("bank_asia","Bank Asia PLC.","private"),("trust","Trust Bank PLC.","private"),
("jamuna","Jamuna Bank PLC.","private"),("brac","BRAC Bank PLC.","private"),
("nrbc","NRB Commercial Bank PLC.","private"),("sbac","SBAC Bank PLC.","private"),
("meghna","Meghna Bank PLC.","private"),("midland","Midland Bank PLC.","private"),
("padma","Padma Bank PLC.","private"),("nrb","NRB Bank PLC.","private"),
("modhumoti","Modhumoti Bank PLC.","private"),("shimanto","Shimanto Bank PLC.","private"),
("community","Community Bank Bangladesh PLC.","private"),("bengal","Bengal Commercial Bank PLC.","private"),
("citizens","Citizens Bank PLC.","private"),
("islami","Islami Bank Bangladesh PLC.","islamic"),("icb_islamic","ICB Islamic Bank Ltd.","islamic"),
("al_arafah","Al-Arafah Islami Bank PLC.","islamic"),("social_islami","Social Islami Bank PLC.","islamic"),
("exim","EXIM Bank PLC.","islamic"),("first_security","First Security Islami Bank PLC.","islamic"),
("shahjalal","Shahjalal Islami Bank PLC.","islamic"),("union","Union Bank PLC.","islamic"),
("standard_islamic","Standard Bank PLC.","islamic"),("global_islami","Global Islami Bank PLC.","islamic"),
)
BANKS = tuple(Institution(*row) for row in _BANKS)

_MFS = (
("rocket","ROCKET","Dutch-Bangla Bank PLC."),("bkash","bKash","bKash Ltd."),
("mycash","MYCash","Mercantile Bank PLC."),("mcash","Islami Bank mCash","Islami Bank Bangladesh PLC."),
("tap","Trust And Pay (tap)","Trust And Pay Ltd."),("firstcash","FirstCash","First Security Islami Bank PLC."),
("upay","Upay","UCB Fintech Company Ltd."),("ok_wallet","OK Wallet","One Bank PLC."),
("rupalicash","RUPALICASH","Rupali Bank PLC."),("telecash","TeleCash","Southeast Bank PLC."),
("islamic_wallet","Islamic Wallet","Al-Arafah Islami Bank PLC."),("meghna_pay","Meghna Pay","Meghna Bank PLC."),
("nagad","Nagad","Bangladesh Post Office (interim approval noted by BB)"),
("lenden","LENDEN","Prime Bank FinTech Limited"),
)
MFS_PROVIDERS = tuple(Institution(code, name, "mfs", notes=f"Provider: {owner}. No API credentials bundled.") for code,name,owner in _MFS)
PAYMENT_RAILS = tuple(Institution(code,name,"payment_rail","rail_participant_only") for code,name in (
("npsb","National Payment Switch Bangladesh (NPSB)"),
("beftn","Bangladesh Electronic Funds Transfer Network (BEFTN)"),
("bacps","Bangladesh Automated Cheque Processing System (BACPS)"),
("rtgs","Bangladesh Real Time Gross Settlement (BD-RTGS)"),
))
PUBLIC_DOCS_CONNECTORS = (Institution("nagorikpay","Nagorikpay","payment_gateway","public_docs_sandbox",
"Public docs advertise a separate sandbox for Direct Payment API only; verify current terms."),)

def all_institutions() -> tuple[Institution, ...]:
    return BANKS + MFS_PROVIDERS + PAYMENT_RAILS + PUBLIC_DOCS_CONNECTORS

def get_institution(code: str) -> Institution:
    for institution in all_institutions():
        if institution.code == code:
            return institution
    raise KeyError(f"Unknown Bangladesh institution/rail code: {code}")

def enabled_for_live(code: str) -> bool:
    get_institution(code)
    return False
