import sqlite3
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.init_db()

    def get_connection(self):
        db_dir = os.path.dirname(self.db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
        return sqlite3.connect(self.db_path)

    def init_db(self):
        """Initialize the database with required tables."""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Create table for storing email metadata and processing status
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS processed_emails (
                email_id TEXT PRIMARY KEY,
                thread_id TEXT,
                sender TEXT,
                subject TEXT,
                body TEXT,
                reply_body TEXT,
                processed_at TIMESTAMP,
                status TEXT
            )
        ''')
        
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully.")

    def is_email_processed(self, email_id: str) -> bool:
        """Check if an email has already been processed."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT 1 FROM processed_emails WHERE email_id = ?', (email_id,))
        result = cursor.fetchone()
        conn.close()
        return result is not None

    def get_email_status(self, email_id: str) -> str | None:
        """Get the latest status for an email ID, if it exists."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT status FROM processed_emails WHERE email_id = ?', (email_id,))
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else None

    def mark_email_processed(self, email_data: dict, reply_body: str, status: str = "PROCESSED"):
        """Save processed email details to the database."""
        conn = self.get_connection()
        cursor = conn.cursor()
        email_id = str(email_data.get('id') or email_data.get('email_id') or "")
        thread_id = str(email_data.get('message_id') or email_data.get('thread_id') or "")
        sender = str(email_data.get('sender') or "")
        subject = str(email_data.get('subject') or "")
        body = str(email_data.get('body') or "")[:5000]
        safe_reply_body = str(reply_body or "")[:5000]
        safe_status = str(status or "PROCESSED")
        processed_at = datetime.now().isoformat()
        
        try:
            cursor.execute('''
                INSERT INTO processed_emails (email_id, thread_id, sender, subject, body, reply_body, processed_at, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(email_id) DO UPDATE SET
                    thread_id=excluded.thread_id,
                    sender=excluded.sender,
                    subject=excluded.subject,
                    body=excluded.body,
                    reply_body=excluded.reply_body,
                    processed_at=excluded.processed_at,
                    status=excluded.status
            ''', (
                email_id,
                thread_id,
                sender,
                subject,
                body,
                safe_reply_body,
                processed_at,
                safe_status
            ))
            conn.commit()
            logger.info(f"Email {email_id} marked as processed.")
        finally:
            conn.close()
