from pydantic import BaseModel
import os
import psycopg

# strict data blueprint
class IntakeRecord(BaseModel):
    request_id: str
    raw_text: str
    redacted_text: str | None = None
    category: str | None = None
    confidence: float | None = None
    status: str = "PENDING"
    
def create_request (conn, record: IntakeRecord, actor: str = "system") -> IntakeRecord:    
    with conn.transaction():
        with conn.cursor() as cur:      # send to sql
            cur.execute(
                """
                INSERT INTO requests (request_id, raw_text, status)
                VALUES (%s, %s, %s)
                """,
                (record.request_id, record.raw_text, record.status),
            )
            
            cur.execute(
                """
                INSERT INTO audit_ledger (request_id, from_status, to_status, actor, details)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (record.request_id, None, record.status, actor, "Request created")
            )
    
    return record


def complete_request(conn, request_id: str, redacted_text: str, category: str, confidence: float, actor: str = "worker") -> str:
    with conn.transaction():
            with conn.cursor() as cur:
                status = 'PROCESSED' if confidence >= 0.85 else 'NEEDS_REVIEW'
                
                cur.execute(
                    """
                    UPDATE requests
                    SET redacted_text = %s, category = %s, confidence = %s, status = %s, updated_at = NOW()
                    WHERE request_id = %s                    
                    """,
                    (redacted_text, category, confidence, status, request_id)
                )
                
                if status == 'NEEDS_REVIEW':
                    reason = f"Low confidence: {confidence:.2f}"
                    cur.execute(
                        """
                        INSERT INTO review_queue (request_id, reason)
                        VALUES (%s, %s)
                        """,
                        (request_id, reason)
                    )
                
                details = f"Completed with confidence {confidence:.2f}"
                cur.execute(
                    """
                    INSERT INTO audit_ledger (request_id, from_status, to_status, actor, details)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (request_id, "PENDING", status, actor, details)
                )
    
    return status
    
def process_next_pending(conn, processor_fn, actor: str = "worker") -> str | None:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT request_id, raw_text
                FROM requests
                WHERE status = 'PENDING'
                ORDER BY created_at
                LIMIT 1
                FOR UPDATE SKIP LOCKED
                """
            )
            row = cur.fetchone()     # select
            if row is None:
                return None          # No PENDING claims left in the queue
            request_id, raw_text = row
            
            redacted_text, category, confidence = processor_fn(raw_text)    # processes raw text
            
            complete_request(conn,
                            request_id=request_id,
                            redacted_text=redacted_text,
                            category = category,
                            confidence = confidence,
                            actor = actor
                            )
    return request_id

if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        a = IntakeRecord(request_id = "1", 
                         raw_text = "this is mark, my email is mark123@gmail.com")
        b = IntakeRecord(request_id = "2", 
                         raw_text = "this is marc, my driver's license number is 12345678")
        
        create_request(conn, a)
        complete_request(conn,
                         request_id=a.request_id,
                         redacted_text="this is [NAME], my email is [EMAIL]",
                         category = "general",
                         confidence = 0.90,
                         )
        create_request(conn, b)
        complete_request(conn,
                        request_id=b.request_id,
                        redacted_text="this is [NAME], my driver's license number is [NUMBER]",
                        category = "general",
                        confidence = 0.60,
                        )
    
    
    
