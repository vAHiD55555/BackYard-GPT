#!/usr/bin/env python3
"""BackYard-GPT: paper-only multi-agent trading harness; Python stdlib only."""
# Market data has a dedicated token; the trader cannot submit its own quotes.
import os,json,time,hmac,hashlib,sqlite3,threading,urllib.request,resource
from decimal import Decimal
from pathlib import Path
from datetime import datetime,timezone
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parent
def load_env_file():
 p=ROOT/".env"
 if not p.exists(): return
 for line in p.read_text(encoding="utf-8").splitlines():
  line=line.strip()
  if not line or line.startswith("#") or "=" not in line: continue
  k,v=line.split("=",1); k=k.strip(); v=v.strip().strip('"').strip("'")
  if k and k not in os.environ: os.environ[k]=v
load_env_file()
DATA=Path(os.getenv("BACKYARD_DATA_DIR",str(ROOT/"var")))
if not DATA.is_absolute(): DATA=(ROOT/DATA).resolve()
LOG_DIR=DATA/"logs"
EVENT_LOG=LOG_DIR/"events.jsonl"
DB=DATA/"backyard.sqlite3"
STARTED_AT=time.time()
ADMIN=os.getenv("BACKYARD_ADMIN_TOKEN","")
KAI=os.getenv("KAI_API_TOKEN","")
MARKET=os.getenv("MARKET_DATA_TOKEN","")
GEMINI=os.getenv("GEMINI_API_KEY","")
GEMINI_MODEL=os.getenv("GEMINI_MODEL","gemini-2.5-flash")
CF_ACCOUNT=os.getenv("CLOUDFLARE_ACCOUNT_ID","")
CF_TOKEN=os.getenv("CLOUDFLARE_API_TOKEN","")
CF_MODEL=os.getenv("CLOUDFLARE_MODEL","@cf/meta/llama-3.1-8b-instruct")
PORT=int(os.getenv("PORT","8080"))
DAILY=Decimal(os.getenv("MAX_DAILY_DRAWDOWN","0.04"))
OVERALL=Decimal(os.getenv("MAX_OVERALL_DRAWDOWN","0.10"))
TRADE_RISK=Decimal(os.getenv("MAX_TRADE_RISK","0.005"))
TOTAL_RISK=Decimal(os.getenv("MAX_TOTAL_OPEN_RISK","0.015"))
MAX_LEV=Decimal(os.getenv("MAX_LEVERAGE","2"))
SYMBOLS={"BTCUSDT","ETHUSDT","SOLUSDT","XAUUSD"}
LOCK=threading.RLock()
D=lambda x: Decimal(str(x))
def utc(): return datetime.now(timezone.utc).isoformat()
def db():
 DATA.mkdir(parents=True,exist_ok=True); c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row
 c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON"); return c
def init():
 DATA.mkdir(parents=True,exist_ok=True); LOG_DIR.mkdir(parents=True,exist_ok=True)
 with db() as c:
  c.executescript("""
  CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS quotes(symbol TEXT PRIMARY KEY,bid TEXT,ask TEXT,ts REAL,source TEXT);
  CREATE TABLE IF NOT EXISTS quote_ticks(id INTEGER PRIMARY KEY,ts REAL,symbol TEXT,bid TEXT,ask TEXT,source TEXT);
  CREATE INDEX IF NOT EXISTS idx_quote_ticks_ts_symbol ON quote_ticks(ts,symbol);
  CREATE TABLE IF NOT EXISTS equity_marks(id INTEGER PRIMARY KEY,ts REAL,balance TEXT,equity TEXT,unrealized TEXT);
  CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,ts TEXT,symbol TEXT,side TEXT,qty TEXT,entry TEXT,stop TEXT,status TEXT);
  CREATE TABLE IF NOT EXISTS positions(id TEXT PRIMARY KEY,symbol TEXT,side TEXT,qty TEXT,entry TEXT,stop TEXT,opened TEXT,status TEXT,exit TEXT,pnl TEXT);
  CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,ts TEXT,level TEXT,kind TEXT,actor TEXT,payload TEXT);
  CREATE TABLE IF NOT EXISTS trader_ledger(id INTEGER PRIMARY KEY,ts TEXT,event TEXT,amount TEXT,balance TEXT,hash TEXT);
  CREATE TABLE IF NOT EXISTS system_ledger(id INTEGER PRIMARY KEY,ts TEXT,event TEXT,amount TEXT,balance TEXT,hash TEXT);
  CREATE TABLE IF NOT EXISTS votes(id INTEGER PRIMARY KEY,ts TEXT,agent TEXT,verdict TEXT,rationale TEXT);
  CREATE TABLE IF NOT EXISTS trust(source TEXT PRIMARY KEY,submitted INTEGER DEFAULT 0,accepted INTEGER DEFAULT 0,rejected INTEGER DEFAULT 0,wins INTEGER DEFAULT 0,losses INTEGER DEFAULT 0);
  """)
  if "source" not in {r["name"] for r in c.execute("PRAGMA table_info(positions)")}: c.execute("ALTER TABLE positions ADD COLUMN source TEXT NOT NULL DEFAULT 'unknown'")
  if "closed_at" not in {r["name"] for r in c.execute("PRAGMA table_info(positions)")}: c.execute("ALTER TABLE positions ADD COLUMN closed_at TEXT NOT NULL DEFAULT ''")
  if "source" not in {r["name"] for r in c.execute("PRAGMA table_info(orders)")}: c.execute("ALTER TABLE orders ADD COLUMN source TEXT NOT NULL DEFAULT 'unknown'")
  defaults={"balance":"100.00","system_balance":"100.00","initial":"100.00","day_start":"100.00","day_key":datetime.now(timezone.utc).date().isoformat(),"locked":"0","lock_reason":"","gemini_status":"not_configured","gemini_last":"","advisor_status":"idle"}
  for k,v in defaults.items(): c.execute("INSERT OR IGNORE INTO meta VALUES(?,?)",(k,v))
def get(k,default=""):
 with db() as c:
  r=c.execute("SELECT v FROM meta WHERE k=?",(k,)).fetchone(); return r["v"] if r else default
def put(k,v):
 with db() as c: c.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",(k,str(v)))
def log(kind,actor,payload,level="INFO"):
 event={"ts":utc(),"level":str(level)[:16],"kind":str(kind)[:80],"actor":str(actor)[:80],"payload":payload}
 line=json.dumps(event,ensure_ascii=False,default=str)[:8000]
 try:
  with db() as c: c.execute("INSERT INTO events(ts,level,kind,actor,payload) VALUES(?,?,?,?,?)",(event["ts"],event["level"],event["kind"],event["actor"],json.dumps(payload,ensure_ascii=False,default=str)[:4000]))
 except Exception as e:
  try:
   LOG_DIR.mkdir(parents=True,exist_ok=True)
   with open(EVENT_LOG,"a",encoding="utf-8") as f:
    f.write(json.dumps({"ts":utc(),"level":"ERROR","kind":"SQLITE_EVENT_WRITE_FAILED","actor":"logger","payload":{"error":str(e)[:300]}},ensure_ascii=False)+"\n"); f.flush(); os.fsync(f.fileno())
  except Exception: pass
 try:
  LOG_DIR.mkdir(parents=True,exist_ok=True)
  with LOCK:
   with open(EVENT_LOG,"a",encoding="utf-8") as f:
    f.write(line+"\n"); f.flush(); os.fsync(f.fileno())
 except Exception:
  try:
   with db() as c: c.execute("INSERT INTO events(ts,level,kind,actor,payload) VALUES(?,?,?,?,?)",(utc(),"ERROR","FILE_LOG_WRITE_FAILED","logger",json.dumps({"path":str(EVENT_LOG)})))
  except Exception: pass
def record_signal(source,accepted):
 source=str(source or "unknown")[:80]
 with db() as c:
  c.execute("INSERT INTO trust(source,submitted,accepted,rejected) VALUES(?,1,?,?) ON CONFLICT(source) DO UPDATE SET submitted=submitted+1,accepted=accepted+excluded.accepted,rejected=rejected+excluded.rejected",(source,1 if accepted else 0,0 if accepted else 1))
def lock(reason):
 put("locked","1"); put("lock_reason",reason); log("SYSTEM_LOCK","risk_guard",{"reason":reason},"CRITICAL")
def money(x): return format(D(x).quantize(Decimal("0.00000001")),"f")
def reconcile():
 with db() as c:
  a=c.execute("SELECT event,amount,balance FROM trader_ledger ORDER BY id").fetchall()
  b=c.execute("SELECT event,amount,balance FROM system_ledger ORDER BY id").fetchall()
 if len(a)!=len(b): lock("dual_ledger_count_mismatch"); return False
 x=y=D("100")
 for p,q in zip(a,b):
  x+=D(p["amount"]); y+=D(q["amount"])
  if p["event"]!=q["event"] or D(p["amount"])!=D(q["amount"]) or x!=D(p["balance"]) or y!=D(q["balance"]) or x!=y:
   lock("dual_ledger_mismatch"); return False
 if x!=D(get("balance")) or y!=D(get("system_balance")): lock("dual_ledger_balance_mismatch"); return False
 return True
def post(event,amount):
 amount=D(amount); ts=utc()
 with db() as c:
  tb=D(c.execute("SELECT v FROM meta WHERE k='balance'").fetchone()[0])+amount
  sb=D(c.execute("SELECT v FROM meta WHERE k='system_balance'").fetchone()[0])+amount
  for table,bal,gen in (("trader_ledger",tb,"TRADER"),("system_ledger",sb,"SYSTEM")):
   row=c.execute(f"SELECT hash FROM {table} ORDER BY id DESC LIMIT 1").fetchone()
   prev=row["hash"] if row else gen
   digest=hashlib.sha256(f"{prev}|{event}|{amount}|{bal}|{ts}".encode()).hexdigest()
   c.execute(f"INSERT INTO {table}(ts,event,amount,balance,hash) VALUES(?,?,?,?,?)",(ts,event,str(amount),str(bal),digest))
  c.execute("UPDATE meta SET v=? WHERE k='balance'",(str(tb),)); c.execute("UPDATE meta SET v=? WHERE k='system_balance'",(str(sb),))
 if not reconcile(): raise ValueError("dual_ledger_mismatch")
 return tb
def quote(symbol):
 with db() as c: r=c.execute("SELECT * FROM quotes WHERE symbol=?",(symbol,)).fetchone()
 return r if r and time.time()-r["ts"]<=45 else None
def put_quote(d):
 s=str(d.get("symbol","")).upper(); bid=D(d.get("bid")); ask=D(d.get("ask"))
 if s not in SYMBOLS or bid<=0 or ask<bid: raise ValueError("invalid_quote")
 with db() as c:
  now=time.time(); src=str(d.get("source","adapter"))[:80]
  c.execute("INSERT INTO quotes VALUES(?,?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET bid=excluded.bid,ask=excluded.ask,ts=excluded.ts,source=excluded.source",(s,str(bid),str(ask),now,src))
  c.execute("INSERT INTO quote_ticks(ts,symbol,bid,ask,source) VALUES(?,?,?,?,?)",(now,s,str(bid),str(ask),src))
 log("QUOTE_UPDATE","market_adapter",{"symbol":s,"bid":str(bid),"ask":str(ask),"source":d.get("source","adapter")})
 # Trigger simulated protective stops immediately when a trusted quote crosses them.
 with db() as c: open_positions=c.execute("SELECT id,side,stop FROM positions WHERE symbol=? AND status='OPEN'",(s,)).fetchall()
 for p in open_positions:
  crossed=(p["side"]=="LONG" and bid<=D(p["stop"])) or (p["side"]=="SHORT" and ask>=D(p["stop"]))
  if crossed: close_position(p["id"])
def unrealized():
 total=D("0")
 with db() as c:
  ps=c.execute("SELECT * FROM positions WHERE status='OPEN'").fetchall()
  qs={r["symbol"]:r for r in c.execute("SELECT * FROM quotes")}
 for p in ps:
  q=qs.get(p["symbol"])
  if q and time.time()-q["ts"]<=45:
   mark=(D(q["bid"])+D(q["ask"]))/2
   total+=(mark-D(p["entry"]))*D(p["qty"])*(1 if p["side"]=="LONG" else -1)
 return total
def state():
 bal=D(get("balance")); eq=bal+unrealized(); initial=D(get("initial")); day=D(get("day_start"))
 today=datetime.now(timezone.utc).date().isoformat()
 if get("day_key")!=today:
  put("day_key",today); put("day_start",money(eq)); day=eq
 dd=max(D("0"),(day-eq)/day) if day else D("0")
 od=max(D("0"),(initial-eq)/initial)
 if dd>=DAILY: lock("daily_drawdown_limit")
 if od>=OVERALL: lock("overall_drawdown_limit")
 with db() as c: symbols=[r["symbol"] for r in c.execute("SELECT DISTINCT symbol FROM positions WHERE status='OPEN'")]
 stale=any(quote(symbol) is None for symbol in symbols)
 return {"balance":money(bal),"equity":money(eq),"unrealized":money(eq-bal),"daily_drawdown_pct":money(dd*100),"overall_drawdown_pct":money(od*100),"market_data_stale":stale,"locked":get("locked")=="1","lock_reason":get("lock_reason")}
def gemini_fresh():
 if not GEMINI or not get("gemini_last"): return False
 try: age=(datetime.now(timezone.utc)-datetime.fromisoformat(get("gemini_last"))).total_seconds()
 except Exception: return False
 return age<=150 and get("gemini_status") in {"ok","warn"}
def submit(d):
 allowed={"symbol","side","qty","stop_loss","source","client_order_id"}
 if not isinstance(d,dict) or set(d)-allowed: raise ValueError("invalid_order_schema")
 s=str(d.get("symbol","")).upper(); side=str(d.get("side","")).upper()
 if s not in SYMBOLS or side not in {"LONG","SHORT"}: raise ValueError("instrument_or_side_not_allowed")
 qty=D(d.get("qty")); stop=D(d.get("stop_loss"))
 if qty<=0 or stop<=0: raise ValueError("positive_qty_and_stop_required")
 if get("locked")=="1": raise ValueError("system_locked")
 if not gemini_fresh(): raise ValueError("gemini_supervision_missing_or_stale")
 if not reconcile(): raise ValueError("ledger_locked")
 q=quote(s)
 if not q: raise ValueError("fresh_market_quote_required")
 entry=D(q["ask"] if side=="LONG" else q["bid"])
 if (side=="LONG" and stop>=entry) or (side=="SHORT" and stop<=entry): raise ValueError("invalid_stop_loss")
 fee=entry*qty*D("0.0006"); risk=abs(entry-stop)*qty+fee; risk_state=state()
 if risk_state["market_data_stale"]: raise ValueError("open_position_market_data_stale")
 eq=D(risk_state["equity"])
 if get("locked")=="1": raise ValueError("system_locked")
 if risk>eq*TRADE_RISK: raise ValueError("per_trade_risk_limit")
 if entry*qty>eq*MAX_LEV: raise ValueError("leverage_limit")
 with db() as c:
  if d.get("client_order_id") and c.execute("SELECT 1 FROM orders WHERE id=?",(str(d["client_order_id"]),)).fetchone(): raise ValueError("duplicate_order")
  ps=c.execute("SELECT qty,entry,stop FROM positions WHERE status='OPEN'").fetchall()
  agg=sum((abs(D(p["entry"])-D(p["stop"]))*D(p["qty"]) for p in ps),D("0"))
  if agg+risk>eq*TOTAL_RISK: raise ValueError("aggregate_risk_limit")
 source=str(d.get("source","kai9000"))[:80]
 cid=str(d.get("client_order_id",""))[:80]
 safechars="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:-"
 if any(ch not in safechars for ch in source+cid): raise ValueError("invalid_source_or_client_order_id")
 oid=cid or hashlib.sha256(f"{time.time_ns()}|{s}|{side}".encode()).hexdigest()[:20]
 with LOCK:
  with db() as c:
   c.execute("INSERT INTO orders(id,ts,symbol,side,qty,entry,stop,status,source) VALUES(?,?,?,?,?,?,?,?,?)",(oid,utc(),s,side,str(qty),str(entry),str(stop),"FILLED_PAPER",source))
   c.execute("INSERT INTO positions(id,symbol,side,qty,entry,stop,opened,status,exit,pnl,source) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(oid,s,side,str(qty),str(entry),str(stop),utc(),"OPEN","","",source))
  post("open_fee:"+oid,-fee)
 record_signal(source,True)
 log("PAPER_FILL","kai9000",{"id":oid,"symbol":s,"side":side,"qty":str(qty),"entry":str(entry),"stop":str(stop),"fee":str(fee)})
 return {"order_id":oid,"status":"FILLED_PAPER","entry":str(entry),"fee":str(fee)}
def close_position(pid):
 with LOCK:
  with db() as c: p=c.execute("SELECT * FROM positions WHERE id=? AND status='OPEN'",(pid,)).fetchone()
  if not p: raise ValueError("position_not_open")
  q=quote(p["symbol"])
  if not q: raise ValueError("fresh_market_quote_required")
  ex=D(q["bid"] if p["side"]=="LONG" else q["ask"]); qty=D(p["qty"]); en=D(p["entry"])
  gross=(ex-en)*qty*(1 if p["side"]=="LONG" else -1); fee=ex*qty*D("0.0006"); net=gross-fee
  with db() as c: c.execute("UPDATE positions SET status='CLOSED',exit=?,pnl=?,closed_at=? WHERE id=?",(str(ex),str(net),utc(),pid))
  post("close_net:"+pid,net); log("PAPER_CLOSE","admin",{"id":pid,"gross":str(gross),"fee":str(fee),"net":str(net)})
  return {"position_id":pid,"net_pnl":str(net)}
def request(url,payload,headers=None):
 data=json.dumps(payload).encode(); req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json",**(headers or {})})
 with urllib.request.urlopen(req,timeout=15) as r: return json.loads(r.read().decode())
def review_gemini():
 if not GEMINI: put("gemini_status","not_configured"); return
 snap=snapshot()
 prompt=("Act as permanent independent supervisor for a PAPER ONLY harness. You cannot trade or alter rules. "
 "Review risk, data freshness, open positions and agent conduct. Return JSON with verdict OK, WARN, or PAUSE and rationale. "
 "Only use PAUSE for a material safety concern. Snapshot: "+json.dumps(snap))
 url=f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI}"
 try:
  r=request(url,{"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseMimeType":"application/json"}})
  obj=json.loads(r["candidates"][0]["content"]["parts"][0]["text"]); verdict=str(obj.get("verdict","WARN")).upper()
  if verdict not in {"OK","WARN","PAUSE"}: verdict="WARN"
  put("gemini_status",verdict.lower()); put("gemini_last",utc())
  with db() as c: c.execute("INSERT INTO votes(ts,agent,verdict,rationale) VALUES(?,?,?,?)",(utc(),"gemini",verdict,str(obj.get("rationale",""))[:1500]))
  log("GEMINI_REVIEW","gemini",{"verdict":verdict,"rationale":obj.get("rationale",""),"model":GEMINI_MODEL})
  if verdict=="PAUSE": lock("gemini_supervisor_pause")
 except Exception as e:
  put("gemini_status","error"); log("GEMINI_ERROR","gemini",{"error":str(e)[:250]},"ERROR")
def supervisor():
 log("SUPERVISOR_STARTED","system",{"interval_seconds":60,"gemini_configured":bool(GEMINI)})
 while True:
  started=time.monotonic()
  try:
   review_gemini()
   put("supervisor_last_cycle",utc())
   mark_equity()
   put("supervisor_last_duration_ms",str(round((time.monotonic()-started)*1000,2)))
   put("supervisor_cycles",str(int(get("supervisor_cycles","0"))+1))
   log("SUPERVISOR_HEARTBEAT","system",{"cycle":int(get("supervisor_cycles","0")),"duration_ms":get("supervisor_last_duration_ms"),"gemini_status":get("gemini_status")})
  except Exception as e:
   put("supervisor_last_error",str(e)[:300])
   log("SUPERVISOR_CYCLE_ERROR","system",{"error":str(e)[:500]},"ERROR")
  time.sleep(60)
def consult_cf(question):
 if not CF_ACCOUNT or not CF_TOKEN:
  put("advisor_status","not_configured")
  log("CF_ADVISOR_SKIPPED","system",{"reason":"optional_credentials_missing"},"WARNING")
  return {"skipped":True,"reason":"cloudflare_not_configured"}
 url=f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/ai/run/{CF_MODEL}"
 try:
  result=request(url,{"messages":[{"role":"user","content":"You are an on-demand third opinion. Do not execute trades or override local risk rules. Question: "+question[:1200]+" Snapshot: "+json.dumps(snapshot())}]},{"Authorization":"Bearer "+CF_TOKEN})
  log("CF_ADVISOR_SUCCESS","cloudflare",{"model":CF_MODEL,"question":question[:300]})
  return result
 except Exception as e:
  log("CF_ADVISOR_ERROR","cloudflare",{"model":CF_MODEL,"error":str(e)[:300]},"ERROR")
  raise
def snapshot():
 s=state()
 with db() as c:
  ps=[dict(x) for x in c.execute("SELECT * FROM positions WHERE status='OPEN' ORDER BY opened DESC")]
  ts=[dict(x) for x in c.execute("SELECT * FROM positions ORDER BY opened DESC LIMIT 40")]
  ev=[dict(x) for x in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 60")]
  votes=[dict(x) for x in c.execute("SELECT * FROM votes ORDER BY id DESC LIMIT 10")]
  trust=[dict(x) for x in c.execute("SELECT * FROM trust ORDER BY submitted DESC LIMIT 50")]
  quotes=[{"symbol":r["symbol"],"bid":r["bid"],"ask":r["ask"],"age_seconds":round(time.time()-r["ts"],1),"fresh":time.time()-r["ts"]<=45,"source":r["source"]} for r in c.execute("SELECT * FROM quotes")]
 return {"mode":"PAPER_ONLY","starting_balance":"100.00",**s,"positions":ps,"trades":ts,"events":ev,"votes":votes,"signal_trust":trust,"quotes":quotes,"gemini":{"status":get("gemini_status"),"configured":bool(GEMINI),"required_for_orders":True,"last_check":get("gemini_last")},"optional_services":{"cloudflare_advisor":"configured" if CF_ACCOUNT and CF_TOKEN else "not_configured","market_data_adapter":"configured" if MARKET else "not_configured"},"auth_config":{"admin_token":"configured" if ADMIN else "missing","kai_token":"configured" if KAI else "missing"},"advisor_status":get("advisor_status"),"runtime":{"uptime_seconds":round(time.time()-STARTED_AT,1),"pid":os.getpid(),"storage_path":str(DATA),"database_bytes":DB.stat().st_size if DB.exists() else 0,"event_log_bytes":EVENT_LOG.stat().st_size if EVENT_LOG.exists() else 0,"supervisor_cycles":int(get("supervisor_cycles","0")),"supervisor_last_cycle":get("supervisor_last_cycle"),"supervisor_last_duration_ms":get("supervisor_last_duration_ms"),"supervisor_last_error":get("supervisor_last_error"),"memory_peak_kb":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"cpu_user_seconds":round(resource.getrusage(resource.RUSAGE_SELF).ru_utime,2),"cpu_system_seconds":round(resource.getrusage(resource.RUSAGE_SELF).ru_stime,2),"disk_free_bytes":os.statvfs(DATA).f_bavail*os.statvfs(DATA).f_frsize}}
def mark_equity():
 try:
  bal=D(get("balance","100")); eq=bal+unrealized()
  with db() as c: c.execute("INSERT INTO equity_marks(ts,balance,equity,unrealized) VALUES(?,?,?,?)",(time.time(),str(bal),str(eq),str(eq-bal)))
 except Exception as e: log("EQUITY_MARK_ERROR","reporting",{"error":str(e)[:200]},"ERROR")
def daily_report(day=None):
 day=day or datetime.now(timezone.utc).date().isoformat()
 day=datetime.fromisoformat(day).date().isoformat()
 start=datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp(); end=start+86400
 lo=datetime.fromtimestamp(start,timezone.utc).isoformat(); hi=datetime.fromtimestamp(end,timezone.utc).isoformat()
 with db() as c:
  events=[dict(x) for x in c.execute("SELECT ts,level,kind,actor,payload FROM events WHERE ts>=? AND ts<? ORDER BY id",(lo,hi))]
  ticks=[dict(x) for x in c.execute("SELECT ts,symbol,bid,ask,source FROM quote_ticks WHERE ts>=? AND ts<? ORDER BY ts",(start,end))]
  closed=[dict(x) for x in c.execute("SELECT symbol,side,qty,entry,exit,pnl,opened,source,closed_at FROM positions WHERE status='CLOSED' AND closed_at>=? AND closed_at<?",(lo,hi))]
  marks=[dict(x) for x in c.execute("SELECT ts,balance,equity,unrealized FROM equity_marks WHERE ts>=? AND ts<? ORDER BY ts",(start,end))]
  ledger=[dict(x) for x in c.execute("SELECT ts,event,amount,balance FROM trader_ledger WHERE ts>=? AND ts<? ORDER BY id",(lo,hi))]
  prior=c.execute("SELECT balance FROM trader_ledger WHERE ts<? ORDER BY id DESC LIMIT 1",(lo,)).fetchone()
  opened=c.execute("SELECT COUNT(*) n FROM positions WHERE status='OPEN'").fetchone()["n"]
 st=state(); opening=D(ledger[0]["balance"])-D(ledger[0]["amount"]) if ledger else D(prior["balance"] if prior else get("initial","100"))
 ending=D(ledger[-1]["balance"]) if ledger else opening
 realized=sum((D(x["pnl"] or "0") for x in closed),D("0"))
 high=max((D(x["equity"]) for x in marks),default=D(st["equity"])); low=min((D(x["equity"]) for x in marks),default=D(st["equity"]))
 models={}
 for name in ("kai9000","gemini","cloudflare"):
  mine=[e for e in events if e["actor"]==name or (name=="kai9000" and e["kind"].startswith("MCP_TOOL_")) or (name=="cloudflare" and e["kind"].startswith("CF_ADVISOR_")) or (name=="gemini" and e["kind"].startswith("GEMINI_"))]
  good=sum(e["kind"] in {"MCP_TOOL_SUCCESS","GEMINI_REVIEW","CF_ADVISOR_SUCCESS"} for e in mine)
  bad=sum(e["level"] in {"ERROR","CRITICAL"} or e["kind"] in {"MCP_TOOL_ERROR","GEMINI_ERROR"} for e in mine)
  outcomes=[x for x in closed if x.get("source")==name]
  wins=sum(D(x["pnl"] or "0")>0 for x in outcomes)
  models[name]={"events":len(mine),"success":good,"errors":bad,"presence":round(100*good/len(mine),1) if mine else None,"trade_samples":len(outcomes),"quality":round(100*wins/len(outcomes),1) if len(outcomes)>=10 else None}
 market={}
 for symbol in sorted({x["symbol"] for x in ticks}):
  group=[x for x in ticks if x["symbol"]==symbol]
  mids=[(D(x["bid"])+D(x["ask"]))/2 for x in group]; first,last=mids[0],mids[-1]
  market[symbol]={"n":len(group),"change":(last-first)/first*100 if first else D("0"),"range":(max(mids)-min(mids))/first*100 if first else D("0")}
 errors=[e for e in events if e["level"] in {"ERROR","CRITICAL"} or "ERROR" in e["kind"]]
 lines=[f"# گزارش روزانه BackYard-GPT — {day} UTC","","> PAPER ONLY | سرمایه مبنا: 100 USD | اعداد فقط از داده‌های ثبت‌شده استخراج شده‌اند.","","## ۱. سرمایه و عملکرد حساب","",f"- موجودی آغاز روز: **{opening:.4f} USD**",f"- آخرین موجودی ثبت‌شده: **{ending:.4f} USD**",f"- تغییر موجودی: **{ending-opening:+.4f} USD**",f"- سود/زیان تحقق‌یافته معاملات بسته: **{realized:+.4f} USD**",f"- بیشینه/کمینه ارزش حساب ثبت‌شده: **{high:.4f} / {low:.4f} USD**",f"- ارزش حساب فعلی: **{D(st['equity']):.4f} USD**",f"- افت روزانه: **{st['daily_drawdown_pct']}%** | افت کل: **{st['overall_drawdown_pct']}%**",f"- معاملات بسته: **{len(closed)}** | موقعیت‌های باز فعلی: **{opened}**","","## ۲. افت‌وخیز بازار"]
 if market:
  for sym,v in market.items(): lines.append(f"- **{sym}**: {v['n']} به‌روزرسانی؛ تغییر اول تا آخر {v['change']:+.3f}%؛ دامنه مشاهده‌شده {v['range']:.3f}%.")
 else: lines.append("- داده تاریخی قیمت امروز ثبت نشده؛ نوسان بازار قابل محاسبه نیست.")
 lines += ["","## ۳. حضور و عملکرد مدل‌ها","","| مدل | رویداد | موفق | خطا | امتیاز حضور/سلامت | کیفیت تصمیم |","|---|---:|---:|---:|---:|---:|"]
 for name,v in models.items(): lines.append(f"| {name} | {v['events']} | {v['success']} | {v['errors']} | {str(v['presence'])+'%' if v['presence'] is not None else 'N/A'} | {str(v['quality'])+'%' if v['quality'] is not None else 'N/A ('+str(v['trade_samples'])+' نمونه)'} |")
 lines += ["","امتیاز حضور/سلامت نسبت رویدادهای موفق قابل‌شناسایی به کل رویدادهاست؛ معیار کیفیت تصمیم نیست. کیفیت به‌صورت نرخ برد خام فقط پس از حداقل ۱۰ معامله بسته و منتسب به همان مدل نمایش داده می‌شود؛ پیش از آن N/A است و به‌تنهایی معیار نهایی کیفیت نیست.","","## ۴. خطاها و هشدارها"]
 if errors:
  for e in errors[:40]: lines.append(f"- {e['ts']} **{e['kind']}** ({e['actor']}): {e['payload'][:300]}")
 else: lines.append("- خطای ERROR/CRITICAL ثبت‌شده‌ای در بازه پیدا نشد.")
 lines += ["","## ۵. داده آموزشی و بازبینی","",f"- رویدادهای بازه: {len(events)}؛ معاملات بسته دارای نتیجه: {len(closed)}.","- نمونه‌های آموزشی از معاملات بسته و نتیجه واقعی استخراج می‌شوند؛ استدلال یا داده ثبت‌نشده جعل نمی‌شود.","- نمونه‌ها ابتدا نیازمند بازبینی‌اند؛ فقط پس از تأیید وارد مجموعه معتبر می‌شوند.","- فعلاً مجموعه ارزیابی/آموزش آفلاین تولید می‌شود؛ هیچ مدل خودکار تغییر نمی‌کند.","","## ۶. کیفیت داده و محدودیت‌ها","",f"- تیک‌های قیمت: {len(ticks)}؛ نقاط ارزش حساب: {len(marks)}.","- نبود داده به‌معنای صفر یا موفقیت نیست. زمان‌ها UTC هستند.",""]
 return "\n".join(lines)
def training_dataset():
 with db() as c: rows=[dict(x) for x in c.execute("SELECT id,symbol,side,qty,entry,exit,pnl,opened,source,closed_at FROM positions WHERE status='CLOSED' ORDER BY closed_at")]
 for row in rows:
  row["label"]="profitable" if D(row["pnl"] or "0")>0 else "loss_or_flat"; row["review_status"]="needs_review"; row["training_source"]="paper_trade_outcome"
 return rows
def daily_archive_loop():
 last=""
 while True:
  now=datetime.now(timezone.utc); today=now.date().isoformat()
  if last!=today:
   day=(now.date()-__import__("datetime").timedelta(days=1)).isoformat()
   try:
    folder=DATA/"reports"; folder.mkdir(parents=True,exist_ok=True); target=folder/f"{day}.md"
    if not target.exists():
     report=daily_report(day); target.write_text(report,encoding="utf-8")
     log("DAILY_REPORT_ARCHIVED","reporting",{"date":day,"path":str(target)})
   except Exception as e: log("DAILY_REPORT_ERROR","reporting",{"error":str(e)[:300]},"ERROR")
   last=today
  time.sleep(30)
def authorized(h,token):
 try:
  v=h.get("Authorization","")
 except AttributeError:
  v=getattr(getattr(h,"headers",None),"get",lambda *_:"" )("Authorization","")
 return bool(token) and hmac.compare_digest(v,"Bearer "+token)
MCP_TOOLS=[
 {"name":"get_account_status","description":"Read the USD 100 paper account balance, equity and overall system state. Read-only.","inputSchema":{"type":"object","properties":{} }},
 {"name":"get_risk_status","description":"Read drawdown limits, lock status, and Gemini supervisor freshness. Read-only.","inputSchema":{"type":"object","properties":{} }},
 {"name":"get_open_positions","description":"List current simulated open positions. Read-only.","inputSchema":{"type":"object","properties":{} }},
 {"name":"get_recent_trades","description":"Read recent simulated positions and closed trades. Read-only.","inputSchema":{"type":"object","properties":{} }},
 {"name":"get_signal_trust","description":"Read the local signal-source trust bank: accepted/rejected signal counts and historical outcomes. Read-only.","inputSchema":{"type":"object","properties":{} }},
 {"name":"submit_paper_order","description":"Submit a simulated order only. Requires fresh trusted quotes, fresh Gemini review, a valid stop-loss, and all local risk checks.","inputSchema":{"type":"object","properties":{"symbol":{"type":"string","enum":["BTCUSDT","ETHUSDT","SOLUSDT","XAUUSD"]},"side":{"type":"string","enum":["LONG","SHORT"]},"qty":{"type":"string"},"stop_loss":{"type":"string"},"source":{"type":"string"},"client_order_id":{"type":"string"}},"required":["symbol","side","qty","stop_loss"]}},
 {"name":"close_paper_position","description":"Close an existing simulated position at the latest fresh quote. Does not place a real order.","inputSchema":{"type":"object","properties":{"position_id":{"type":"string"}},"required":["position_id"]}}
]
def mcp_result(req_id,result):
 return {"jsonrpc":"2.0","id":req_id,"result":result}
def mcp_call(name,args):
 if name=="get_account_status": return {k:v for k,v in snapshot().items() if k not in {"events","votes","trades","positions"}}
 if name=="get_risk_status": return {k:snapshot()[k] for k in ("locked","lock_reason","daily_drawdown_pct","overall_drawdown_pct","market_data_stale","gemini")}
 if name=="get_open_positions": return snapshot()["positions"]
 if name=="get_recent_trades": return snapshot()["trades"]
 if name=="get_signal_trust": return snapshot()["signal_trust"]
 if name=="submit_paper_order": return submit(args)
 if name=="close_paper_position": return close_position(str(args.get("position_id","")))
 raise ValueError("unknown_tool")
class H(BaseHTTPRequestHandler):
 def log_message(self,fmt,*args):
  try:
   path=urlparse(self.path).path
   status=int(args[1]) if len(args)>1 and str(args[1]).isdigit() else 0
   if self.command!="GET" or status>=400:
    log("HTTP_ACCESS","http",{"method":self.command,"path":path,"status":status})
  except Exception: pass
 def send(self,status,obj,ctype="application/json"):
  b=(json.dumps(obj,ensure_ascii=False,default=str) if ctype.startswith("application/json") else obj).encode() if isinstance(obj,str) else json.dumps(obj,ensure_ascii=False,default=str).encode()
  self.send_response(status); self.send_header("Content-Type",ctype+"; charset=utf-8"); self.send_header("Content-Length",str(len(b))); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(b)
 def body(self):
  n=int(self.headers.get("Content-Length","0"))
  if n>12000: raise ValueError("payload_too_large")
  return json.loads(self.rfile.read(n) or b"{}")
 def do_GET(self):
  path=urlparse(self.path).path
  if path=="/": return self.send(200,(ROOT/"static/index.html").read_text(encoding="utf-8"),"text/html")
  if path=="/healthz": return self.send(200,{"ok":True,"mode":"PAPER_ONLY"})
  kai=path.startswith("/api/kai/")
  if not authorized(self.headers,KAI if kai else ADMIN): return self.send(401,{"error":"unauthorized"})
  if path=="/api/kai/welcome" or path=="/api/agents/welcome":
   return self.send(200,{"welcome":(ROOT/"MODEL_WELCOME.md").read_text(encoding="utf-8"),"status":snapshot()})
  if path in {"/api/status","/api/kai/status"}: return self.send(200,snapshot())
  if path=="/api/logs/export":
   return self.send(200,EVENT_LOG.read_text(encoding="utf-8") if EVENT_LOG.exists() else "","text/plain")
  if path=="/api/reports/daily":
   from urllib.parse import parse_qs
   day=parse_qs(urlparse(self.path).query).get("date",[None])[0]
   day=datetime.fromisoformat(day).date().isoformat() if day else datetime.now(timezone.utc).date().isoformat()
   report=daily_report(day); report_dir=DATA/"reports"; report_dir.mkdir(parents=True,exist_ok=True)
   report_path=report_dir/f"{day}.md"
   report_path.write_text(report,encoding="utf-8")
   return self.send(200,{"date":day or datetime.now(timezone.utc).date().isoformat(),"markdown":report,"archive":str(report_path)})
  if path=="/api/reports/daily/export":
   from urllib.parse import parse_qs
   day=parse_qs(urlparse(self.path).query).get("date",[datetime.now(timezone.utc).date().isoformat()])[0]
   day=datetime.fromisoformat(day).date().isoformat()
   report=daily_report(day); report_dir=DATA/"reports"; report_dir.mkdir(parents=True,exist_ok=True); (report_dir/f"{day}.md").write_text(report,encoding="utf-8")
   return self.send(200,report,"text/markdown")
  if path=="/api/training/dataset": return self.send(200,{"examples":training_dataset(),"policy":"offline_review_only"})
  if path=="/api/training/dataset/export":
   rows=training_dataset(); body="".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows)
   return self.send(200,body,"application/x-ndjson")
  if path=="/api/logs":
   with db() as c: return self.send(200,{"events":[dict(x) for x in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100")]})
  if path=="/api/ledger":
   with db() as c:
    a=[dict(x) for x in c.execute("SELECT * FROM trader_ledger ORDER BY id DESC LIMIT 100")]
    b=[dict(x) for x in c.execute("SELECT * FROM system_ledger ORDER BY id DESC LIMIT 100")]
   return self.send(200,{"trader":a,"system":b,"reconciled":reconcile()})
  return self.send(404,{"error":"not_found"})
 def do_POST(self):
  path=urlparse(self.path).path
  if path=="/mcp":
   if not authorized(self.headers,KAI): return self.send(401,{"error":"unauthorized"})
   try:
    d=self.body(); method=d.get("method"); req_id=d.get("id")
    if method=="notifications/initialized": return self.send(202,{})
    if method=="initialize":
     result={"protocolVersion":"2025-03-26","capabilities":{"tools":{"listChanged":False}},"serverInfo":{"name":"backyard-gpt","version":"0.1.0"}}
     body=mcp_result(req_id,result)
     raw=json.dumps(body).encode()
     self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(raw))); self.end_headers(); self.wfile.write(raw); return
    if method=="ping": return self.send(200,mcp_result(req_id,{}))
    if method=="tools/list": return self.send(200,mcp_result(req_id,{"tools":MCP_TOOLS}))
    if method=="tools/call":
     params=d.get("params",{}); name=params.get("name",""); args=params.get("arguments",{})
     try:
      result=mcp_call(name,args)
      log("MCP_TOOL_SUCCESS","kai9000",{"tool":name})
      payload={"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False,default=str)}],"structuredContent":result,"isError":False}
     except Exception as e:
      if name=="submit_paper_order": record_signal(args.get("source","kai9000"),False)
      log("MCP_TOOL_ERROR","kai9000",{"tool":name,"error":str(e)[:400]},"ERROR")
      payload={"content":[{"type":"text","text":str(e)[:500]}],"isError":True}
     return self.send(200,mcp_result(req_id,payload))
    if req_id is None: return self.send(202,{})
    return self.send(200,{"jsonrpc":"2.0","id":req_id,"error":{"code":-32601,"message":"Method not found"}})
   except Exception as e:
    return self.send(400,{"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":str(e)[:200]}})
  kai=path.startswith("/api/kai/")
  if path=="/api/market/quotes":
   if not authorized(self.headers,MARKET): return self.send(401,{"error":"unauthorized"})
  elif not authorized(self.headers,KAI if kai else ADMIN): return self.send(401,{"error":"unauthorized"})
  try:
   d=self.body()
   if path=="/api/kai/orders": return self.send(201,submit(d))
   if path in {"/api/quotes","/api/market/quotes"}: put_quote(d); return self.send(200,{"ok":True})
   if path=="/api/positions/close": return self.send(200,close_position(str(d.get("position_id",""))))
   if path=="/api/supervisor/check": review_gemini(); return self.send(200,{"status":get("gemini_status"),"last_check":get("gemini_last")})
   if path=="/api/advisor/consult":
    put("advisor_status","working"); result=consult_cf(str(d.get("question",""))); put("advisor_status","skipped" if result.get("skipped") else "completed"); log("CF_ADVISOR","cloudflare",{"question":str(d.get("question",""))[:300]}); return self.send(200,{"result":result})
   if path=="/api/system/unlock":
    if d.get("confirm")!="I_ACCEPT_PAPER_RISK": return self.send(400,{"error":"explicit_confirmation_required"})
    put("locked","0"); put("lock_reason",""); log("MANUAL_UNLOCK","admin",{},"WARNING"); return self.send(200,{"ok":True})
   return self.send(404,{"error":"not_found"})
  except Exception as e:
   if path=="/api/kai/orders":
    try: record_signal(d.get("source","kai9000"),False)
    except Exception: pass
   log("API_ERROR","kai" if kai else "admin",{"path":path,"error":str(e)[:250]},"ERROR")
   return self.send(400,{"error":str(e)[:250]})
def main():
 init()
 if not reconcile(): lock("startup_ledger_reconciliation_failed")
 threading.Thread(target=supervisor,daemon=True,name="gemini-supervisor").start()
 threading.Thread(target=daily_archive_loop,daemon=True,name="daily-report-archiver").start()
 missing=[name for name,value in (("BACKYARD_ADMIN_TOKEN",ADMIN),("KAI_API_TOKEN",KAI),("GEMINI_API_KEY",GEMINI),("MARKET_DATA_TOKEN",MARKET)) if not value]
 optional_missing=[name for name,value in (("CLOUDFLARE_ACCOUNT_ID",CF_ACCOUNT),("CLOUDFLARE_API_TOKEN",CF_TOKEN)) if not value]
 if missing: print("WARNING: missing settings (server will still start): "+", ".join(missing))
 if optional_missing: print("INFO: optional Cloudflare advisor disabled; missing: "+", ".join(optional_missing))
 if not GEMINI: print("WARNING: Gemini is required for new paper orders; order submission will remain fail-closed")
 log("SYSTEM_START","system",{"mode":"PAPER_ONLY","port":PORT,"storage_path":str(DATA),"database":str(DB),"event_log":str(EVENT_LOG),"missing_settings":missing,"optional_missing":optional_missing})
 print(f"BackYard-GPT PAPER_ONLY on 0.0.0.0:{PORT}")
 print(f"Persistent data: {DATA} | Event journal: {EVENT_LOG}")
 ThreadingHTTPServer(("0.0.0.0",PORT),H).serve_forever()
if __name__=="__main__": main()
