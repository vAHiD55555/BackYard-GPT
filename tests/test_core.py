import os,sys,tempfile,unittest
from pathlib import Path
os.environ["BACKYARD_DATA_DIR"]=tempfile.mkdtemp()
os.environ["BACKYARD_ADMIN_TOKEN"]="admin-test"
os.environ["KAI_API_TOKEN"]="kai-test"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app

class HarnessTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  app.init()
  app.GEMINI="test-gemini-key"
 def test_jsonl_event_journal(self):
  app.log("TEST_PERSISTENCE","unit_test",{"ok":True})
  lines=app.EVENT_LOG.read_text(encoding="utf-8").splitlines()
  self.assertTrue(any(__import__("json").loads(line).get("kind")=="TEST_PERSISTENCE" for line in lines))
 def test_daily_markdown_report(self):
  app.put_quote({"symbol":"BTCUSDT","bid":"69000","ask":"69010","source":"test-feed"})
  report=app.daily_report()
  self.assertIn("# گزارش روزانه BackYard-GPT",report)
  self.assertIn("BTCUSDT",report)
  self.assertIn("حضور و عملکرد مدل‌ها",report)
 def test_training_dataset_marks_review_required(self):
  rows=app.training_dataset()
  self.assertTrue(all(x["review_status"]=="needs_review" for x in rows))
 def test_dual_ledgers_reconcile(self): self.assertTrue(app.reconcile())
 def test_bad_symbol_rejected(self):
  with self.assertRaises(ValueError): app.put_quote({"symbol":"UNKNOWN","bid":"10","ask":"11"})
 def test_missing_quote_rejected(self):
  with self.assertRaises(ValueError): app.submit({"symbol":"XAUUSD","side":"LONG","qty":"0.001","stop_loss":"1"})
 def test_stop_direction_rejected(self):
  app.put("gemini_status","ok"); app.put("gemini_last",app.utc())
  app.put_quote({"symbol":"BTCUSDT","bid":"69000","ask":"69010"})
  with self.assertRaisesRegex(ValueError,"invalid_stop_loss"):
   app.submit({"symbol":"BTCUSDT","side":"LONG","qty":"0.000001","stop_loss":"70000"})
 def test_stop_loss_auto_closes(self):
  app.put("gemini_status","ok"); app.put("gemini_last",app.utc())
  app.put_quote({"symbol":"ETHUSDT","bid":"3000","ask":"3001"})
  result=app.submit({"symbol":"ETHUSDT","side":"LONG","qty":"0.0001","stop_loss":"2990","client_order_id":"stop-test-1"})
  app.put_quote({"symbol":"ETHUSDT","bid":"2989","ask":"2990"})
  with app.db() as c:
   p=c.execute("SELECT status FROM positions WHERE id=?",(result["order_id"],)).fetchone()
  self.assertEqual(p["status"],"CLOSED")
 def test_supervisor_fail_closed(self):
  app.put("gemini_status","not_configured"); app.put("gemini_last","")
  with self.assertRaisesRegex(ValueError,"gemini_supervision_missing_or_stale"):
   app.submit({"symbol":"BTCUSDT","side":"LONG","qty":"0.000001","stop_loss":"68000"})
 def test_extra_field_rejected(self):
  with self.assertRaisesRegex(ValueError,"invalid_order_schema"):
   app.submit({"symbol":"BTCUSDT","side":"LONG","qty":"0.001","stop_loss":"65000","admin":True})

if __name__=="__main__": unittest.main()
