import os
import time
from concurrent.futures import ThreadPoolExecutor
import psycopg
import pytest
from ledger import IntakeRecord, create_request, process_next_pending

DATABASE_URL = os.environ["DATABASE_URL"]

# auto clean up before every test
@pytest.fixture(autouse=True)
def clean_db():
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE requests CASCADE;")

def test_high_confidence_routes_to_processed():
    def fake_processor(raw_text):
        return ("[REDACTED]", "claim", 0.95)

    with psycopg.connect(DATABASE_URL) as conn:
        # insert 1 pending claim
        create_request(conn, IntakeRecord(request_id="req-1", raw_text="My car broke"))
        
        # process the claim
        processed_id = process_next_pending(conn, fake_processor, actor="worker-1")
        
        # check postgresql
        assert processed_id == "req-1"
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM requests WHERE request_id = %s", ("req-1",))
            assert cur.fetchone()[0] == "PROCESSED"
            cur.execute("SELECT COUNT(*) FROM review_queue")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT COUNT(*) FROM audit_ledger")
            assert cur.fetchone()[0] == 2
            
def test_low_confidence_routes_to_review_queue():
    def fake_processor(raw_text):
        return ("[REDACTED]", "claim", 0.60)
    
    with psycopg.connect(DATABASE_URL) as conn:
        # insert 1 pending claim
        create_request(conn, IntakeRecord(request_id="req-1", raw_text="My car broke"))
        
        # process the claim
        processed_id = process_next_pending(conn, fake_processor, actor="worker-1")
        
        # check postgresql
        assert processed_id == "req-1"
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM requests WHERE request_id = %s", ("req-1",))
            assert cur.fetchone()[0] == "NEEDS_REVIEW"
            cur.execute("SELECT COUNT(*) FROM review_queue")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT COUNT(*) FROM audit_ledger")
            assert cur.fetchone()[0] == 2

def test_30_concurrent_workers_no_double_processing():
    def slow_processor(raw_text):
        time.sleep(0.05)
        return ("[REDACTED]", "claim", 0.95)
    
    def worker(worker_num):
        with psycopg.connect(DATABASE_URL) as conn:
            return process_next_pending(conn, slow_processor, actor=f"worker-{worker_num}")
    
    with psycopg.connect(DATABASE_URL) as conn:
        for i in range(30):
            req_id = f"req-{i}"
            create_request(conn, IntakeRecord(request_id=req_id, raw_text="My car broke"))
            
        with ThreadPoolExecutor(max_workers=30) as pool:
            results = list(pool.map(worker, range(30)))
            
        assert None not in results
        assert len(set(results)) == 30
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM requests WHERE status = 'PENDING'")
            assert cur.fetchone()[0] != "PENDING"
            cur.execute("SELECT COUNT(*) FROM audit_ledger")
            assert cur.fetchone()[0] == 60
            
