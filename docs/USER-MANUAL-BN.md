# Sovereign AI — ব্যবহারকারী নির্দেশিকা (বাংলা)

**পাঠক:** নতুন ব্যবহারকারী, প্রতিষ্ঠান প্রশাসক, বিশ্লেষক ও অপারেটর  
**প্রকল্প:** Sovereign AI — multi-institution financial AI platform  
**ধরন:** স্থানীয় synthetic demo / development starter  
**সর্বশেষ হালনাগাদ:** ২০২৬-১২-১১

> **গুরুত্বপূর্ণ সতর্কতা:** এই সংস্করণটি শেখা, পরীক্ষা ও synthetic demo-র জন্য। এটি certified banking system নয়। Demo-তে বাস্তব গ্রাহক, হিসাব, লেনদেন, পরিচয়পত্র, কার্ড, পেমেন্ট বা sanctions data দেবেন না। AI-এর risk/fraud ফলাফল কেবল advisory prototype; কোনো আর্থিক সিদ্ধান্ত স্বয়ংক্রিয়ভাবে নেওয়ার জন্য ব্যবহার করা যাবে না।

---

## ১. Sovereign AI কী?

Sovereign AI হলো financial institution-এর জন্য তৈরি একটি private AI workspace ও workflow platform foundation। এর প্রধান অংশ:

- **Web console:** ব্রাউজার থেকে login, AI assistant ও উপলব্ধ dashboard ব্যবহার।
- **API:** FastAPI backend; authentication, permission check ও business endpoints।
- **Database:** PostgreSQL; tenant-scoped data ও audit metadata।
- **Local AI:** Ollama; নিজস্ব Docker environment-এ model inference।
- **Workers:** document processing, email ও audit delivery-এর background কাজ।
- **Demo bank APIs:** ১১টি পৃথক read-only synthetic mock bank API; এগুলো ১১টি পূর্ণাঙ্গ স্বতন্ত্র banking core নয়।

## ২. কী কী লাগবে?

প্রস্তাবিত local demo পরিবেশ:

- Docker Desktop (Windows/macOS) অথবা Docker Engine (Linux)।
- Docker Compose v2।
- অন্তত ৮ GB RAM; বেশি RAM ও free disk থাকলে ভালো।
- প্রথমবার image ও AI model নামানোর জন্য internet connection।
- Git (repository clone/pull করার জন্য)।
- Browser: Chrome, Firefox বা Edge-এর সাম্প্রতিক সংস্করণ।

**গুরুত্বপূর্ণ:** প্রথমবার চালু হলে Docker image এবং Ollama model download হবে। এতে সময় ও disk space লাগতে পারে।

## ৩. Project চালু করা

### ৩.১ Repository সংগ্রহ

Repository: https://github.com/mah-shamim/sovereign-ai

Linux/macOS terminal:

```bash
git clone https://github.com/mah-shamim/sovereign-ai.git
cd sovereign-ai
```

Windows PowerShell:

```powershell
git clone https://github.com/mah-shamim/sovereign-ai.git
cd sovereign-ai
```

আপনার কাছে repository আগে থেকেই থাকলে সেটির project root folder-এ যান।

### ৩.২ Demo চালু — Linux/macOS

```bash
sh ./demo.sh
```

### ৩.৩ Demo চালু — Windows PowerShell

```powershell
.\demo.ps1
```

Launcher স্থানীয় `.env.demo` file-এ random secrets ও demo account password তৈরি/সংরক্ষণ করে, প্রয়োজনীয় Docker image টানে, database migration চালায়, service চালু করে এবং synthetic demo data seed করে। Existing `.env.demo` সাধারণত overwrite করা হয় না। File-টি source control-এ commit করবেন না।

### ৩.৪ চালু হয়েছে কি না যাচাই

```bash
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo ps
```

প্রয়োজন হলে log দেখুন:

```bash
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f
```

Seed/model download-এর log:

```bash
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f ollama-model-init demo-seed
```

## ৪. কোন URL-এ কী পাবেন?

| কাজ | URL |
|---|---|
| Main web console | http://localhost:3000 |
| API health | http://localhost:8000/health |
| API documentation (Swagger/OpenAPI) | http://localhost:8000/docs |
| Demo Bank 01 health | http://localhost:8101/health |
| Demo Bank 02 health | http://localhost:8102/health |
| Demo Bank 03 health | http://localhost:8103/health |
| Demo Bank 04 health | http://localhost:8104/health |
| Demo Bank 05 health | http://localhost:8105/health |
| Demo Bank 06 health | http://localhost:8106/health |
| Demo Bank 07 health | http://localhost:8107/health |
| Demo Bank 08 health | http://localhost:8108/health |
| Demo Bank 09 health | http://localhost:8109/health |
| Demo Bank 10 health | http://localhost:8110/health |
| Demo Bank 11 health | http://localhost:8111/health |

প্রতিটি mock bank API-তে health endpoint ছাড়া অন্যান্য route signed request চায়। এগুলো read-only synthetic data দেয়; live bank বা payment network-এর সঙ্গে যুক্ত নয়।

## ৫. Demo account ও password

Demo launcher চারটি পরিচিত demo account প্রস্তুত করে:

| ব্যবহারকারী | Email | Role |
|---|---|---|
| Platform administrator | `admin@example.com` | `platform_admin` |
| Risk analyst | `risk.analyst@example.com` | `risk_analyst` |
| Fraud analyst | `fraud.analyst@example.com` | `fraud_analyst` |
| Compliance officer | `compliance.officer@example.com` | `compliance_officer` |

Password source code-এ hard-code করা নেই। আপনার কম্পিউটারের project root-এ থাকা ignored `.env.demo` file-এ password রাখা হয়।

Linux/macOS-এ নিজের terminal-এ দেখতে:

```bash
grep -E '^(BOOTSTRAP_ADMIN_EMAIL|BOOTSTRAP_ADMIN_PASSWORD|DEMO_RISK_PASSWORD|DEMO_FRAUD_PASSWORD|DEMO_COMPLIANCE_PASSWORD)=' .env.demo
```

Windows PowerShell-এ:

```powershell
Select-String -Path .env.demo -Pattern '^(BOOTSTRAP_ADMIN_EMAIL|BOOTSTRAP_ADMIN_PASSWORD|DEMO_RISK_PASSWORD|DEMO_FRAUD_PASSWORD|DEMO_COMPLIANCE_PASSWORD)='
```

এগুলো secret। Terminal output screenshot, chat, issue, email বা log-এ শেয়ার করবেন না। `.env.demo` GitHub-এ upload/commit করবেন না। Demo account-এর password production-এ ব্যবহার করা যাবে না।

## ৬. প্রথমবার Login

1. Browser-এ http://localhost:3000 খুলুন।
2. **Email** field-এ আপনার assigned email দিন।
3. **Password** field-এ `.env.demo` থেকে পাওয়া সংশ্লিষ্ট password দিন।
4. **Authenticate** চাপুন।
5. Login সফল হলে authenticated dashboard এবং আপনার permission থাকলে **Users & roles** panel দেখা যাবে।

Login ব্যর্থ হলে email/password সঠিক কি না এবং API healthy কি না পরীক্ষা করুন। বারবার অনুমান করে password চেষ্টা করবেন না; throttling/security controls সক্রিয় থাকতে পারে।

## ৭. Main screen ব্যবহার

### ৭.১ Institution access

এই অংশে login, forgot password এবং password reset করা যায়।

- **Authenticate:** account-এ login।
- **Forgot password?:** account email দিয়ে reset request।
- Reset link পেলে link খুলে অন্তত ১২ অক্ষরের নতুন password দিন।
- Reset link একবার ব্যবহারযোগ্য এবং মেয়াদ শেষ হলে নতুন request করতে হবে।

Local demo-তে password-reset email পাঠানোর জন্য SMTP configure না থাকলে email reset flow কাজ নাও করতে পারে। সে ক্ষেত্রে institution/platform administrator-এর মাধ্যমে password reset করান।

### ৭.২ Private AI assistant

1. Login করুন।
2. Language থেকে **English** অথবা **বাংলা** নির্বাচন করুন।
3. Institution-approved policy/knowledge বিষয়ে প্রশ্ন লিখুন।
4. **Ask Sovereign AI** চাপুন।
5. উত্তরের তথ্য মূল নথি/নীতি দিয়ে যাচাই করুন।

AI উত্তর ভুল, অসম্পূর্ণ বা পুরোনো হতে পারে। AI-কে কখনো একমাত্র সিদ্ধান্তদাতা হিসেবে ব্যবহার করবেন না। কোনো real customer data, account number, PIN, password, API key বা confidential personal data prompt-এ দেবেন না।

### ৭.৩ Dashboard / synthetic records

আপনার account-এর role ও permission অনুযায়ী dashboard-এ demo overview, synthetic account/transaction information, alerts, review workflows বা audit-related information দেখা যেতে পারে। সব ব্যবহারকারী একই তথ্য বা action দেখতে পাবেন না। Access না থাকলে administrator-এর সঙ্গে যোগাযোগ করুন।

Demo data কৃত্রিম। এটিকে বাস্তব গ্রাহক বা ব্যাংক লেনদেনের তথ্য মনে করবেন না।

## ৮. Role ও দায়িত্ব

এই release-এ built-in role catalogue:

| Role key | সাধারণ দায়িত্ব |
|---|---|
| `platform_admin` | Platform-level administration; elevated administrator role grant/manage করতে পারে। |
| `institution_admin` | নিজ প্রতিষ্ঠানের user ও role administration এবং অনুমোদিত institution settings/workflows। |
| `risk_analyst` | Risk-related advisory information পর্যালোচনা। |
| `fraud_analyst` | Fraud alerts/cases পর্যালোচনা ও human disposition। |
| `compliance_officer` | Compliance/AML/KYC workflow ও case review। |
| `employee` | সাধারণ অনুমোদিত user access। |

এটি দায়িত্বের সংক্ষিপ্ত ধারণা; প্রতিটি API action-এর প্রকৃত অনুমতি backend-এর permission catalogue দ্বারা নির্ধারিত। Role থাকলেই সব module-এ প্রবেশাধিকার নিশ্চিত হয় না।

**Role assignment policy:**
- Platform administrator elevated `platform_admin` ও `institution_admin` role grant/manage করতে পারে।
- Institution administrator সাধারণ user/analyst/employee role assign করতে পারে; elevated administrator role দিতে পারে না।
- Built-in role assign করা যায়; এই release-এ arbitrary custom role বা custom permission bundle তৈরি করা যায় না।
- Administrator নিজের role পরিবর্তন বা নিজের account disable করতে পারে না।
- শেষ সক্রিয় platform administrator-কে remove/disable করা যায় না।

## ৯. Administrator: নতুন User তৈরি

শুধু `users.manage` permission থাকা administrator এই কাজ করতে পারবেন।

1. Platform administrator বা institution administrator হিসেবে login করুন।
2. নিচে **Users & roles** panel খুঁজুন।
3. **New user email** field-এ নতুন ব্যবহারকারীর email লিখুন।
4. **Role** dropdown থেকে প্রয়োজনীয় role নির্বাচন করুন।
5. Password field খালি রাখলে system স্বয়ংক্রিয়ভাবে strong temporary password তৈরি করবে। চাইলে নিজের password দিতে পারেন; কমপক্ষে ১৬ অক্ষর হতে হবে।
6. **Create user** চাপুন।
7. System-generated password দেখালে সেটি সঙ্গে সঙ্গে copy করে অনুমোদিত secure channel-এ নতুন ব্যবহারকারীকে দিন।
8. Password একবারই দেখানো হয়; পরে panel-এ আবার দেখা যাবে না।
9. User list refresh করে account তৈরি হয়েছে কি না যাচাই করুন।

একই email আগে থেকে থাকলে duplicate account তৈরি হবে না। ভুল role নির্বাচন করলে পরের ধাপে role update করুন।

## ১০. Role পরিবর্তন

1. **Users & roles** panel-এ user খুঁজুন।
2. **Assigned role** dropdown থেকে নতুন role নির্বাচন করুন।
3. পরিবর্তন সফল হলে user-এর পুরোনো session revoke হবে।
4. সংশ্লিষ্ট ব্যবহারকারীকে আবার login করতে হবে।

বর্তমান UI-তে একবারে একটি role নির্বাচন/দেখানো হয়। Backend API একাধিক role assignment সমর্থন করলেও UI-তে single-role selector আছে। Elevated role assignment-এর জন্য platform administrator প্রয়োজন।

## ১১. User Enable / Disable

- **Disable:** ব্যবহারকারীর account নিষ্ক্রিয় করে এবং তার active session revoke করে।
- **Enable:** নিষ্ক্রিয় account আবার সক্রিয় করে।
- নিজের account disable করা যায় না।
- Institution administrator elevated administrator account manage করতে পারে না।
- শেষ active platform administrator disable করা যায় না।

কোনো কর্মী প্রতিষ্ঠান ছাড়লে প্রতিষ্ঠানের policy অনুযায়ী account disable করুন; শুধু password জানানো বন্ধ করলেই যথেষ্ট নয়।

## ১২. Admin Password Reset

1. User list-এ সংশ্লিষ্ট user খুঁজুন।
2. **Reset password** চাপুন।
3. System নতুন temporary password তৈরি করে একবার দেখাবে।
4. সঙ্গে সঙ্গে copy করে নিরাপদ মাধ্যমে user-কে দিন।
5. পুরোনো session revoke হবে; user-কে নতুন password দিয়ে login করতে হবে।

Password বা reset token audit log, chat, ticket বা source code-এ লিখবেন না।

## ১৩. Password ও account নিরাপত্তা

- প্রত্যেক ব্যক্তির আলাদা account থাকতে হবে; account share করবেন না।
- শক্তিশালী ও unique password ব্যবহার করুন।
- Password, MFA recovery code, reset link, access token বা API key কাউকে দেবেন না।
- অচেনা login বা সন্দেহজনক activity দেখলে administrator-কে জানান।
- Role পরিবর্তন বা password reset-এর পর আবার login করতে হবে।
- User create/role change/status change/password reset-এর মতো admin action tenant audit chain-এ record হয়।
- Public/shared computer-এ কাজ শেষে browser session বন্ধ করুন।

## ১৪. Approval, audit ও human review

Platform-এ maker-checker approval record এবং audit event-এর ভিত্তি রয়েছে। Approval request তৈরি করা এবং অন্য অনুমোদিত reviewer-এর সিদ্ধান্ত নেওয়া আলাদা কাজ; requester নিজের request approve/reject করতে পারে না।

Audit event hash-chain tamper-evident integrity check দিতে পারে, কিন্তু এটি independent WORM storage বা external SIEM-এর বিকল্প নয়।

Risk/fraud score heuristic prototype। Score দেখে স্বয়ংক্রিয়ভাবে account block, transaction reject, fund freeze বা customer deny করবেন না। সব গুরুত্বপূর্ণ সিদ্ধান্ত অনুমোদিত human reviewer নেবেন।

## ১৫. ১১টি Demo Bank API

Demo overlay-তে ১১টি আলাদা mock API container চলে। প্রত্যেকটির আলাদা localhost port ও bank identity আছে। উদাহরণ:

- Bank 01: http://localhost:8101
- Bank 02: http://localhost:8102
- …
- Bank 11: http://localhost:8111

Health পরীক্ষা করতে সংশ্লিষ্ট URL-এর শেষে `/health` ব্যবহার করুন। API route ও schema বুঝতে main API documentation দেখুন: http://localhost:8000/docs

Mock bank route-গুলো signed request চায় এবং read-only synthetic information দেয়। এগুলোকে real banking core, live integration বা production endpoint হিসেবে ব্যবহার করবেন না।

## ১৬. সাধারণ সমস্যা ও সমাধান

### Browser খুলছে না / localhost:3000 connection refused
- Docker Desktop/Engine চালু আছে কি না দেখুন।
- `docker compose ... ps` দিয়ে frontend ও API container status দেখুন।
- Logs দেখুন: `docker compose ... logs -f frontend api`।

### Login failed
- সঠিক email ও matching password ব্যবহার করছেন কি না যাচাই করুন।
- `.env.demo` থেকে password নিজের terminal-এ পড়ুন; chat-এ দেবেন না।
- API health দেখুন: http://localhost:8000/health
- Password reset/admin reset প্রয়োজন হলে administrator-এর সাহায্য নিন।

### API 500 / 503
- `docker compose ... logs -f api` দেখুন।
- Database healthy কি না `docker compose ... ps` দিয়ে যাচাই করুন।
- Migration/seed শেষ হয়েছে কি না demo-seed log দেখুন।
- Error log-এ secret থাকলে সেটি শেয়ার করবেন না; আগে redact করুন।

### AI assistant উত্তর দিচ্ছে না
- Ollama container চালু/healthy কি না দেখুন।
- প্রথমবার model download সম্পূর্ণ হয়েছে কি না দেখুন।
- `ollama-model-init` log দেখুন।
- প্রশ্নের ভাষা English/Bangla সঠিকভাবে নির্বাচন করুন।
- Model ready হওয়ার পর আবার চেষ্টা করুন।

### Users & roles panel দেখা যাচ্ছে না
- Platform/institution administrator account দিয়ে login করুন।
- আপনার account-এ `users.manage` permission আছে কি না নিশ্চিত করুন।
- API ও migration update সম্পূর্ণ হয়েছে কি না যাচাই করুন।

### User তৈরি হচ্ছে না
- Email format সঠিক এবং আগে ব্যবহার করা হয়নি নিশ্চিত করুন।
- নির্বাচিত role আপনার administrator level-এ assign করার অনুমতি আছে কি না দেখুন।
- Error message-এ permission/validation সমস্যা উল্লেখ থাকতে পারে।

## ১৭. Stop, restart ও reset

### Container বন্ধ করা — data রেখে

```bash
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo down
```

### আবার চালু করা

Linux/macOS:

```bash
sh ./demo.sh
```

Windows:

```powershell
.\demo.ps1
```

### সম্পূর্ণ demo data মুছে ফেলা

```bash
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo down -v
```

**সতর্কতা:** `down -v` database, quarantine, downloaded model ও ClamAV volume-সহ local demo data মুছে দেয়। প্রয়োজনীয় data না থাকলে তবেই ব্যবহার করুন। এটি irreversible reset হিসেবে বিবেচনা করুন।

## ১৮. নতুন ব্যবহারকারীর ১০ মিনিটের অনুশীলন

1. নিজের role-এর demo account দিয়ে login করুন।
2. Dashboard-এ কোন কোন section দেখা যায় নোট করুন।
3. AI assistant-এ একটি সাধারণ policy/operations প্রশ্ন করুন।
4. AI উত্তরের তথ্য যাচাই করুন।
5. নিজের role-এর অনুমোদিত synthetic case/alert থাকলে সেটি পড়ুন।
6. কোনো action নেওয়ার আগে permission ও review requirement বুঝুন।
7. Admin হলে একটি test employee account তৈরি করুন।
8. Test account-এর role পরিবর্তন করুন।
9. Test account disable করে আবার enable করুন।
10. কাজ শেষে logout/session বন্ধ করুন এবং test account প্রয়োজন না হলে disable করুন।

## ১৯. Production-এ যাওয়ার আগে

এই demo-কে সরাসরি production bank environment-এ deploy করবেন না। Production-এর আগে অন্তত:

- Independent threat model, penetration test, SAST/DAST ও security review।
- TLS, network segmentation এবং secret manager/KMS/HSM।
- External immutable audit retention / SIEM integration।
- Encrypted backup, isolated restore test ও disaster recovery exercise।
- Institution-specific IAM, MFA/SSO, access review ও offboarding policy।
- Data privacy, legal, regulatory ও records-retention assessment।
- AI model validation, Bangla/English evaluation, human oversight ও model-risk governance।
- Load, resilience, incident response এবং operational monitoring।
- Real data ব্যবহারের আগে লিখিত institutional approval।

## ২০. সহায়ক নথি

- [Project README](../README.md)
- [Architecture](ARCHITECTURE.md)
- [Security model](SECURITY.md)
- [Operations](OPERATIONS.md)
- [Demo setup and workflows](DEMO.md)
- [Admin user and role management](ADMIN-USER-AND-ROLE-MANAGEMENT.md)
- [Release checklist](RELEASE.md)

---

**সহায়তা:** সমস্যা হলে প্রথমে API health, Docker container status এবং সংশ্লিষ্ট service log দেখুন। Log share করার আগে email, password, token, key, customer data ও অন্যান্য secret সম্পূর্ণ redact করুন।
