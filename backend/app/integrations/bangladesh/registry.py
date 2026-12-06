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


# Bangladesh Bank Quarterly NBFC Statistics, October-December 2024.
# The regulator reports 35 finance companies: 3 public + 32 private.
_FINANCE_COMPANIES = (
("agrani_sme","Agrani SME Financing Company Limited","public"),
("biffl","Bangladesh Infrastructure Finance Fund Limited (BIFFL)","public"),
("idcol","Infrastructure Development Company Limited (IDCOL)","public"),
("alliance_finance","Alliance Finance PLC.","private"),
("aviva_finance","Aviva Finance Limited","private"),
("bangladesh_finance","Bangladesh Finance Limited","private"),
("bifc","Bangladesh Industrial Finance Company Limited","private"),
("bay_leasing","Bay Leasing & Investment Limited","private"),
("cvc_finance","CVC Finance Limited","private"),
("dbh_finance","DBH Finance PLC.","private"),
("fareast_finance","Fareast Finance & Investment Limited","private"),
("fas_finance","FAS Finance & Investment Limited","private"),
("first_finance","First Finance Limited","private"),
("gsp_finance","GSP Finance Company (Bangladesh) Limited","private"),
("hajj_finance","Hajj Finance Company Limited","private"),
("idlc_finance","IDLC Finance PLC.","private"),
("iidfc","Industrial and Infrastructure Development Finance Company (IIDFC) PLC.","private"),
("international_leasing","International Leasing and Financial Services Limited","private"),
("ipdc_finance","IPDC Finance PLC.","private"),
("islamic_finance","Islamic Finance and Investment PLC.","private"),
("lankabangla","LankaBangla Finance PLC.","private"),
("meridian_finance","Meridian Finance & Investment Limited","private"),
("midas_financing","MIDAS Financing PLC.","private"),
("national_finance","National Finance Limited","private"),
("national_housing","National Housing Finance PLC.","private"),
("peoples_leasing","People's Leasing and Financial Services Limited","private"),
("phoenix_finance","Phoenix Finance and Investments Limited","private"),
("premier_leasing","Premier Leasing & Finance Limited","private"),
("prime_finance","Prime Finance & Investment Limited","private"),
("sab_inco","Saudi-Bangladesh Industrial & Agricultural Investment Company Limited (SABINCO)","private"),
("sfil_finance","SFIL Finance PLC.","private"),
("uae_bangladesh","The UAE-Bangladesh Investment Company Limited","private"),
("union_capital","Union Capital Limited","private"),
("united_finance","United Finance PLC.","private"),
("uttara_finance","Uttara Finance & Investments Limited","private"),
)
FINANCE_COMPANIES = tuple(Institution(code, name, "finance_company",
    notes=f"Bangladesh Bank NBFC directory snapshot Oct-Dec 2024; ownership group: {group}. No API credentials bundled.")
    for code, name, group in _FINANCE_COMPANIES)

# Non-scheduled specialised banks (separate from scheduled-bank count).
NON_SCHEDULED_BANKS = tuple(Institution(code, name, "non_scheduled_bank") for code, name in (
("ansar_vdp","Ansar-VDP Unnayan Bank"),
("karmasangsthan","Karmasangsthan Bank"),
("grameen","Grameen Bank"),
("jubilee","Jubilee Bank"),
("palli_sanchay","Palli Sanchay Bank"),
))

# Bangladesh Bank authorised PSP/PSO directory snapshot from its payment systems page.
_PSP_PSO = (
("it_consultants","IT Consultants Ltd","pso"),
("software_shop","Software Shop Limited","pso"),
("shurjomukhi","ShurjoMukhi Ltd","pso"),
("portonics","Portonics Limited","pso"),
("soft_tech_innovation","Soft Tech Innovation Limited","pso"),
("ipay","iPay Systems Ltd","psp"),
("d_money","D Money Bangladesh Ltd","psp"),
("recursion_fintech","Recursion FinTech Ltd","psp"),
("green_red","Green & Red Technologies Ltd","psp"),
("progoti_systems","Progoti Systems Ltd","psp"),
("optimum_solutions","Optimum Solution & Services Limited","pso"),
("service_hub","Service Hub Limited","pso"),
("abg_technologies","ABG Technologies Limited","psp"),
("digital_payments","Digital payments Limited","psp"),
("fingerprint_it","Fingerprint Information Technology Limited","pso"),
)
PSP_PSO_PROVIDERS = tuple(Institution(code, name, f"licensed_{kind}",
    notes="Bangladesh Bank published authorised PSP/PSO directory; verify current licence status before onboarding.")
    for code, name, kind in _PSP_PSO)

# 18-Aug-2026 interoperability status is a time-stamped rail participation
# snapshot, not an API entitlement or a statement that all transactions are live.
INTEROPERABLE_PARTICIPANTS_AS_OF = "2026-08-18"
INTEROPERABLE_PARTICIPANTS = (
"Al-Arafah Islami PLC","Bangladesh Commerce Bank Limited","Bangladesh Krishi Bank",
"BASIC Bank PLC","BRAC Bank Limited","Bank Asia Limited","Dhaka Bank PLC",
"Dutch-Bangla Bank PLC","Eastern Bank PLC","Islami Bank Bangladesh PLC",
"Janata Bank PLC","Mutual Trust Bank PLC","Prime Bank PLC","Pubali Bank PLC",
"Shahjalal Islami Bank PLC","Southeast Bank PLC","Standard Islami Bank",
"The City Bank PLC","The Premier Bank PLC","United Commercial Bank PLC",
"Uttara Bank PLC","NRB Commercial Bank PLC","Meghna Bank PLC","Midland Bank Limited",
"Modhumoti Bank PLC","Community Bank Bangladesh Limited","bKash Limited",
"Islami Bank MCash","UPay","Islamic Wallet","Rocket","Trust Axiata Pay - TAP",
"Nagad","TallyPay","Pathao Pay",
)

def all_institutions() -> tuple[Institution, ...]:
    return BANKS + FINANCE_COMPANIES + NON_SCHEDULED_BANKS + MFS_PROVIDERS + PSP_PSO_PROVIDERS + PAYMENT_RAILS + PUBLIC_DOCS_CONNECTORS

def get_institution(code: str) -> Institution:
    for institution in all_institutions():
        if institution.code == code:
            return institution
    raise KeyError(f"Unknown Bangladesh institution/rail code: {code}")

def enabled_for_live(code: str) -> bool:
    get_institution(code)
    return False
