# -*- coding: utf-8 -*-

import os
import sqlite3
import threading
import traceback

from log import lp, ep

def db_factory(db_file = ""):
    """ sqlite3 のコネクションオブジェクトを生成するファクトリ関数 """
    if db_file == "":
        prefix = "/opt/wa/bin"
        if os.environ.get("WA_DB_PREFIX"):
            # Set environment value.
            prefix = os.environ.get("WA_DB_PREFIX")
        # Set default db filename.
        db_file = prefix + "/db"

    db = sqlite3.connect(db_file, isolation_level='IMMEDIATE')
    db.execute('PRAGMA temp_store=MEMORY;')
    db.execute('PRAGMA journal_mode=MEMORY;')

    return db

class db_tls(object):
    def __init__(self):
        super(db_tls, self).__init__()
        self.tls = {}
        self.cond = threading.Condition()
    
    def __del__(self):
        for db in self.tls:
            try: db.close()
            except: pass
        
    def get_db(self):
        self.cond.acquire()
        ident = str(threading.current_thread().ident)
        if ident not in self.tls:
            self.tls[ident] = db_factory()
            lp("db object for thread " + str(ident) + " created ")
        self.cond.release()
        
        return self.tls[ident] 

    def get_locked_cur(self, db = None):
        if db == None:
            db = self.get_db()
        
        return locked_cur(db)

db_tls_instance = db_tls() # singleton instance

class locked_cur(object):
    def __init__(self, db, lock_type = "IMMEDIATE"):
        super(locked_cur, self).__init__()
        self.db = db
        self.lock_type = lock_type
    
    def __del__(self):
        self.cur = None

    def __enter__(self):
        self.cur = self.db.cursor()
        self.__lock(self.cur, self.lock_type)
        return self.cur
    
    def __exit__(self, exc_type, exc_value, tb):
        if exc_type:
            ep(exc_type)
            ep(exc_value)
            traceback.print_tb(tb)
            self.db.rollback()
        else:
            self.__commit()
        
        self.cur = None
        return False
    
    def __lock(self, cur, lock_type):
        if lock_type.upper() not in ["DEFERRED", "IMMEDIATE", "EXCLUSIVE"]:
            ep("unknown lock type " + lock_type)
            lock_type = "IMMEDIATE"

        while(True):
            try:
                cur.execute("BEGIN " + lock_type)
                break
            except Exception as e:
                ep(str(e) + " " + str(threading.currentThread()))
    
    def __commit(self):
        while(True):
            try:
                self.db.commit()
                break
            except Exception as e:
                ep(e)

    def execute(self, sql, param):
        if sql.strip().trim().index("commit") == 0:
            ep("Please do not use commit statement.")
            return None
        return self.cur.execute(sql, param)


