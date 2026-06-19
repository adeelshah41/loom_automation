import os
import sqlite3
import random
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

USE_REAL_DB = os.getenv("USE_REAL_DB", "false").lower() == "true"
ORACLE_DB_USER = os.getenv("ORACLE_DB_USER")
ORACLE_DB_PASSWORD = os.getenv("ORACLE_DB_PASSWORD")
ORACLE_DB_HOST = os.getenv("ORACLE_DB_HOST")
ORACLE_DB_PORT = os.getenv("ORACLE_DB_PORT", "1521")
ORACLE_DB_SERVICE_NAME = os.getenv("ORACLE_DB_SERVICE_NAME")

# Database File for Simulated Mode
SQLITE_DB_PATH = os.path.join(os.path.dirname(__file__), "simulated_looms.db")

# Oracle Client Thick Mode Initialization
oracle_initialized = False
oracledb = None

if USE_REAL_DB:
    try:
        import oracledb
        # Initialize thick mode (requires Oracle Client installed on host/container PATH)
        try:
            oracledb.init_oracle_client()
            oracle_initialized = True
            print("Database: Oracle Client initialized in Thick Mode.")
        except oracledb.ProgrammingError:
            # Already initialized
            oracle_initialized = True
        except Exception as e:
            print(f"Database Warning: Failed to initialize Oracle Client Thick Mode: {e}")
            print("Falling back to Simulated SQLite Mode.")
            USE_REAL_DB = False
    except ImportError:
        print("Database Warning: 'oracledb' package not installed. Falling back to Simulated SQLite Mode.")
        USE_REAL_DB = False

def get_db_connection():
    """Returns a connection context for either Oracle or SQLite."""
    if USE_REAL_DB and oracle_initialized:
        try:
            # We connect using SID since our connection test succeeded with it
            # We try SID first, and then Service Name if SID fails
            try:
                conn = oracledb.connect(
                    user=ORACLE_DB_USER,
                    password=ORACLE_DB_PASSWORD,
                    host=ORACLE_DB_HOST,
                    port=int(ORACLE_DB_PORT),
                    sid=ORACLE_DB_SERVICE_NAME # 'smdb' was successful as SID in test
                )
                return conn
            except Exception as sid_err:
                # Try service name as fallback
                conn = oracledb.connect(
                    user=ORACLE_DB_USER,
                    password=ORACLE_DB_PASSWORD,
                    host=ORACLE_DB_HOST,
                    port=int(ORACLE_DB_PORT),
                    service_name=ORACLE_DB_SERVICE_NAME
                )
                return conn
        except Exception as e:
            print(f"Database Error: Failed to connect to Oracle database: {e}")
            print("Falling back to Simulated SQLite connection.")
            return sqlite3.connect(SQLITE_DB_PATH)
    else:
        # SQLite Simulated Mode
        return sqlite3.connect(SQLITE_DB_PATH)

# ==========================================
# SIMULATED DATABASE SEEDER (SQLite Fallback)
# ==========================================

def init_simulated_db():
    """Initializes and seeds the SQLite database with rich mock data if empty."""
    if USE_REAL_DB:
        return # Do not seed real DB

    conn = sqlite3.connect(SQLITE_DB_PATH)
    cursor = conn.cursor()

    # Create tables matching Oracle Schema
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS RPT_DAILY_LOOM_SUMMARY (
        LOOMID INTEGER,
        SETNO TEXT,
        QLTYCODE TEXT,
        BEAMNO TEXT,
        DATE_OF_REPORT TEXT,
        AVGEFF REAL,
        STDEFF REAL,
        AVGRPM REAL,
        STDRPM REAL,
        RUNTIME REAL,
        WPC INTEGER,
        WPD REAL,
        WPMND REAL,
        WFC INTEGER,
        WFD REAL,
        WFMND REAL,
        LNC INTEGER,
        LND REAL,
        OSC INTEGER,
        OSD REAL,
        POC INTEGER,
        POD REAL,
        LNG1C INTEGER, LNG1D REAL,
        LNG2C INTEGER, LNG2D REAL,
        LNG3C INTEGER, LNG3D REAL,
        LNG4C INTEGER, LNG4D REAL,
        LNG5C INTEGER, LNG5D REAL,
        LNG6C INTEGER, LNG6D REAL,
        LNG7C INTEGER, LNG7D REAL,
        PICKS_PER_INCH INTEGER,
        BEAMLENGTH REAL,
        TOTALENDS INTEGER,
        CONTRACTION REAL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS DETAIL (
        DTR_CODE TEXT PRIMARY KEY,
        LOOM_NO INTEGER,
        LOT_NO TEXT,
        ROLL_NO TEXT,
        MTR REAL,
        T_POINT REAL,
        GRADE TEXT,
        TR_DATE TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS DTL (
        DTR_CODE TEXT,
        ROLL_NO TEXT,
        DEF_CODE TEXT,
        POINTS REAL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS DEFECT_SETUP (
        DEF_CODE TEXT PRIMARY KEY,
        DEF_DESC TEXT,
        PS TEXT
    )
    """)

    # Check if already seeded
    cursor.execute("SELECT COUNT(*) FROM DEFECT_SETUP")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    print("Seeding SQLite simulated database...")

    # Seed 1: Defect Setup
    defects = [
        ("00300001", "Broken End", "WEAVING"),
        ("00300006", "Starting Mark", "WEAVING"),
        ("00300010", "Weft Weaving", "WEAVING"),
        ("00300012", "Loom Fly", "WEAVING"),
        ("00300015", "Double End", "WEAVING"),
        ("00400001", "Yarn Slub", "YARN"),
        ("00500001", "Size Spot", "DYE/SIZE"),
        ("00600001", "Oil Stain", "OTHER")
    ]
    cursor.executemany("INSERT OR REPLACE INTO DEFECT_SETUP VALUES (?, ?, ?)", defects)

    # Seed 2: Looms list (112 looms)
    looms = list(range(301, 358)) + list(range(601, 656))
    
    # We will define a few loom-article characteristics to simulate realistic patterns
    # E.g. Loom 315 struggles with article "9851-SS-HS" (causes high warp breaks & defects)
    # Loom 330 is very efficient on article "9851-SS-HS"
    articles = [
        ("9851-SS-HS", 98, 3200, 110.0, 12.5),
        ("8832-DK-LD", 84, 2800, 120.0, 10.0),
        ("7741-XP-SL", 90, 3100, 100.0, 11.2),
        ("5521-WO-MD", 76, 2400, 130.0, 9.8)
    ]

    random.seed(42)
    start_date = datetime.now() - timedelta(days=150) # 5 months ago
    
    set_counter = 36200

    for i in range(150): # 150 cycles of set allocations
        current_date = start_date + timedelta(days=i)
        
        # Pick 10 random looms to run a set starting on this day
        active_looms = random.sample(looms, 15)
        for loom in active_looms:
            set_no = f"0{set_counter}"
            set_counter += 1
            
            # Select article
            art_no, picks, ends, beam_len, contraction = random.choice(articles)
            
            # Simulate loom specific behavior
            avg_eff = random.uniform(85, 97)
            avg_rpm = random.uniform(500, 600)
            
            # Loom 315 specific issue on 9851-SS-HS
            if loom == 315 and art_no == "9851-SS-HS":
                avg_eff = random.uniform(80, 88)
                avg_rpm = random.uniform(480, 520)
                wpc_base = random.randint(12, 22) # High warp breaks
            elif loom == 330 and art_no == "9851-SS-HS":
                avg_eff = random.uniform(93, 98)
                wpc_base = random.randint(2, 6) # Low warp breaks
            else:
                wpc_base = random.randint(3, 11)
                
            wfc_base = random.randint(2, 8)
            
            # Set duration (runs for 4 to 8 days)
            days = random.randint(4, 8)
            
            total_set_wpc = 0
            total_set_wfc = 0
            
            # Write daily summaries
            for d in range(days):
                rep_date = (current_date + timedelta(days=d)).strftime("%Y-%m-%d")
                
                # Daily variances
                eff = min(max(avg_eff + random.uniform(-3, 3), 50), 99.5)
                rpm = avg_rpm + random.uniform(-15, 15)
                
                wpc = wpc_base + random.randint(-2, 3)
                wpc = max(wpc, 0)
                total_set_wpc += wpc
                
                wfc = wfc_base + random.randint(-1, 2)
                wfc = max(wfc, 0)
                total_set_wfc += wfc
                
                lnc = random.randint(0, 3)
                osc = random.randint(1, 5)
                poc = random.randint(0, 2)
                
                cursor.execute("""
                INSERT INTO RPT_DAILY_LOOM_SUMMARY VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """, (
                    loom, set_no, art_no, f"P-{random.randint(100,999)}", rep_date,
                    eff, random.uniform(0.5, 2.0), rpm, random.uniform(1.0, 5.0),
                    24.0 * (eff / 100.0),
                    wpc, wpc * random.uniform(1.5, 3.0), wpc * 1.2,
                    wfc, wfc * random.uniform(1.0, 2.0), wfc * 0.8,
                    lnc, lnc * 10.0, osc, osc * 5.0, poc, poc * 15.0,
                    # LNG1-LNG7 counts & durations
                    random.choice([0,1]), random.uniform(0, 30),
                    random.choice([0,1]), random.uniform(0, 45),
                    0, 0.0, 0, 0.0, 0, 0.0, 0, 0.0, 0, 0.0,
                    picks, beam_len, ends, contraction
                ))
            
            # Write inspection results (DETAIL & DTL)
            dtr_code = f"DTR-{set_no}-{loom}"
            insp_date = (current_date + timedelta(days=days+2)).strftime("%Y-%m-%d")
            
            # Generate 3 rolls for this set run
            n_rolls = 3
            total_mtr = 0.0
            total_points = 0.0
            
            for r in range(1, n_rolls + 1):
                roll_no = f"{r:03d}"
                mtr = random.uniform(80.0, 150.0)
                total_mtr += mtr
                
                # Determine defects based on set mending/stops
                roll_points = 0.0
                
                # If high warp breaks, add Broken End defects
                if total_set_wpc > 60:
                    broken_ends = random.randint(3, 8)
                    for _ in range(broken_ends):
                        pts = random.choice([1, 2, 4])
                        roll_points += pts
                        cursor.execute("INSERT INTO DTL VALUES (?, ?, ?, ?)", (dtr_code, roll_no, "00300001", pts))
                elif total_set_wpc > 30:
                    broken_ends = random.randint(1, 3)
                    for _ in range(broken_ends):
                        pts = random.choice([1, 2])
                        roll_points += pts
                        cursor.execute("INSERT INTO DTL VALUES (?, ?, ?, ?)", (dtr_code, roll_no, "00300001", pts))
                
                # Add other random defects
                if random.random() < 0.3:
                    pts = random.choice([1, 2, 4])
                    roll_points += pts
                    cursor.execute("INSERT INTO DTL VALUES (?, ?, ?, ?)", (dtr_code, roll_no, "00300006", pts)) # Starting Mark
                
                if random.random() < 0.2:
                    pts = random.choice([1, 2])
                    roll_points += pts
                    cursor.execute("INSERT INTO DTL VALUES (?, ?, ?, ?)", (dtr_code, roll_no, "00400001", pts)) # Yarn Slub
                
                total_points += roll_points
                
            weaving_pts_per_100m = (total_points * 100.0) / total_mtr
            grade = "A" if weaving_pts_per_100m <= 20.0 else "B"
            
            cursor.execute("""
            INSERT INTO DETAIL VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                dtr_code, loom, set_no, "SUMMARY", total_mtr, total_points, grade, insp_date
            ))

    conn.commit()
    conn.close()
    print("Simulated database seeding complete.")

# Initialize the simulated DB if we are running in local mode
init_simulated_db()

# ==========================================
# PRODUCTION AND SIMULATED QUERY FUNCTIONS
# ==========================================

def fetch_set_config(set_no: str, loom_no: str):
    """Tool 1: Fetches the article configuration for a given set."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Support both Oracle string formatting and SQLite parameter styles
    try:
        # In Oracle daily summary, loomid might be stored as integer, let's cast
        query = """
        SELECT 
            QLTYCODE           AS article_no,
            BEAMNO             AS beam_no,
            PICKS_PER_INCH     AS picks_per_inch,
            TOTALENDS          AS total_ends,
            BEAMLENGTH         AS beam_length,
            CONTRACTION        AS contraction
        FROM RPT_DAILY_LOOM_SUMMARY
        WHERE SETNO = ? AND CAST(LOOMID AS VARCHAR(50)) = ?
        LIMIT 1
        """
        # Adapt for Oracle syntax (which doesn't support LIMIT in old versions or requires ROWNUM)
        if USE_REAL_DB:
            query = """
            SELECT * FROM (
                SELECT 
                    QLTYCODE           AS article_no,
                    BEAMNO             AS beam_no,
                    PICKS_PER_INCH     AS picks_per_inch,
                    TOTALENDS          AS total_ends,
                    BEAMLENGTH         AS beam_length,
                    CONTRACTION        AS contraction
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE SETNO = :1 AND TO_CHAR(LOOMID) = :2
            ) WHERE ROWNUM <= 1
            """
            cursor.execute(query, (set_no, str(loom_no)))
        else:
            # SQLite uses ? placeholders
            cursor.execute(query.replace("?", "?"), (set_no, str(loom_no)))
            
        row = cursor.fetchone()
        if row:
            return {
                "article_no": row[0],
                "beam_no": row[1],
                "picks_per_inch": int(row[2]) if row[2] is not None else 0,
                "total_ends": int(row[3]) if row[3] is not None else 0,
                "beam_length": float(row[4]) if row[4] is not None else 0.0,
                "contraction": float(row[5]) if row[5] is not None else 0.0
            }
        return None
    finally:
        conn.close()

def get_loom_history(loom_no: str, limit: int = 7):
    """Tool 2: Fetches rolling average metrics across the last N completed sets on this loom."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Step 1: Find the last N completed sets for this loom
        if USE_REAL_DB:
            query_sets = """
            SELECT * FROM (
                SELECT DISTINCT SETNO, MAX(DATE_OF_REPORT) as end_date
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE TO_CHAR(LOOMID) = :1
                GROUP BY SETNO
                ORDER BY end_date DESC
            ) WHERE ROWNUM <= :2
            """
            cursor.execute(query_sets, (str(loom_no), limit))
        else:
            query_sets = """
            SELECT DISTINCT SETNO, MAX(DATE_OF_REPORT) as end_date
            FROM RPT_DAILY_LOOM_SUMMARY
            WHERE CAST(LOOMID AS VARCHAR(50)) = ?
            GROUP BY SETNO
            ORDER BY end_date DESC
            LIMIT ?
            """
            cursor.execute(query_sets, (str(loom_no), limit))
            
        sets = [r[0] for r in cursor.fetchall()]
        if not sets:
            return {
                "sets_analyzed": 0,
                "avg_efficiency": 0.0,
                "avg_warp_breaks_per_set": 0.0,
                "avg_weft_breaks_per_set": 0.0,
                "avg_rpm": 0.0
            }
            
        # Step 2: Query and aggregate data for these sets
        set_placeholders = ", ".join([f":{i+1}" if USE_REAL_DB else "?" for i in range(len(sets))])
        
        query_agg = f"""
        SELECT 
            AVG(avg_eff)             AS avg_efficiency,
            AVG(warp_breaks)         AS avg_warp_breaks,
            AVG(weft_breaks)         AS avg_weft_breaks,
            AVG(avg_rpm)             AS avg_rpm
        FROM (
            SELECT 
                SETNO,
                AVG(AVGEFF)          AS avg_eff,
                SUM(WPC)             AS warp_breaks,
                SUM(WFC)             AS weft_breaks,
                AVG(AVGRPM)          AS avg_rpm
            FROM RPT_DAILY_LOOM_SUMMARY
            WHERE SETNO IN ({set_placeholders}) AND {"TO_CHAR(LOOMID)" if USE_REAL_DB else "CAST(LOOMID AS VARCHAR(50))"} = {":loom_val" if USE_REAL_DB else "?"}
            GROUP BY SETNO
        )
        """
        
        params = list(sets)
        if USE_REAL_DB:
            # Oracle parameter bindings
            binds = {f"{i+1}": val for i, val in enumerate(sets)}
            binds["loom_val"] = str(loom_no)
            cursor.execute(query_agg, binds)
        else:
            params.append(str(loom_no))
            cursor.execute(query_agg, params)
            
        row = cursor.fetchone()
        if row and row[0] is not None:
            return {
                "sets_analyzed": len(sets),
                "avg_efficiency": round(float(row[0]), 2),
                "avg_warp_breaks_per_set": round(float(row[1]), 1),
                "avg_weft_breaks_per_set": round(float(row[2]), 1),
                "avg_rpm": round(float(row[3]), 1)
            }
            
        return {
            "sets_analyzed": len(sets),
            "avg_efficiency": 90.0,
            "avg_warp_breaks_per_set": 10.0,
            "avg_weft_breaks_per_set": 5.0,
            "avg_rpm": 550.0
        }
    finally:
        conn.close()

def get_article_loom_history(loom_no: str, article_no: str):
    """Tool 3: Fetches how this loom has historically performed on this specific article."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # SQL to find all past runs where LOOM = this loom AND QLTYCODE = this article
        if USE_REAL_DB:
            query = """
            WITH roll_scores AS (
                SELECT 
                    D.LOOM_NO,
                    D.LOT_NO                              AS SET_NO,
                    D.ROLL_NO,
                    ROUND(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) / NULLIF(SUM(D.MTR), 0) * 100, 4) AS roll_pts_per_100m
                FROM DETAIL D
                JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
            ),
            set_defect_rates AS (
                SELECT 
                    LOOM_NO,
                    SET_NO,
                    COUNT(*) AS total_rolls,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS grade_b_rolls,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) / COUNT(*) AS roll_defect_rate
                FROM roll_scores
                GROUP BY LOOM_NO, SET_NO
            )
            SELECT 
                COUNT(*)                        AS times_run,
                AVG(y.roll_defect_rate)         AS hist_avg_pts,
                MIN(y.roll_defect_rate)         AS hist_best_pts,
                MAX(y.roll_defect_rate)         AS hist_worst_pts,
                SUM(CASE WHEN y.roll_defect_rate > 0.10 THEN 1 ELSE 0 END) / COUNT(*) AS pct_grade_b
            FROM (
                SELECT SETNO AS SET_NO, TO_CHAR(LOOMID) AS LOOM_NO, MAX(QLTYCODE) AS article_no
                FROM RPT_DAILY_LOOM_SUMMARY
                GROUP BY SETNO, TO_CHAR(LOOMID)
            ) x
            JOIN set_defect_rates y
                ON x.LOOM_NO = TO_CHAR(y.LOOM_NO)
               AND x.SET_NO  = y.SET_NO
            WHERE x.LOOM_NO = :1 AND x.article_no = :2
            """
            cursor.execute(query, (str(loom_no), article_no))
        else:
            # SQLite query
            query = """
            WITH roll_scores AS (
                SELECT 
                    D.LOOM_NO,
                    D.LOT_NO                              AS SET_NO,
                    D.ROLL_NO,
                    (CAST(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS REAL) / NULLIF(SUM(D.MTR), 0)) * 100.0 AS roll_pts_per_100m
                FROM DETAIL D
                JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
            ),
            set_defect_rates AS (
                SELECT 
                    LOOM_NO,
                    SET_NO,
                    COUNT(*) AS total_rolls,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS grade_b_rolls,
                    CAST(SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS roll_defect_rate
                FROM roll_scores
                GROUP BY LOOM_NO, SET_NO
            )
            SELECT 
                COUNT(*)                        AS times_run,
                AVG(y.roll_defect_rate)         AS hist_avg_pts,
                MIN(y.roll_defect_rate)         AS hist_best_pts,
                MAX(y.roll_defect_rate)         AS hist_worst_pts,
                CAST(SUM(CASE WHEN y.roll_defect_rate > 0.10 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS pct_grade_b
            FROM (
                SELECT SETNO AS SET_NO, CAST(LOOMID AS VARCHAR(50)) AS LOOM_NO, MAX(QLTYCODE) AS article_no
                FROM RPT_DAILY_LOOM_SUMMARY
                GROUP BY SETNO, LOOMID
            ) x
            JOIN set_defect_rates y
                ON x.LOOM_NO = CAST(y.LOOM_NO AS VARCHAR(50))
               AND x.SET_NO  = y.SET_NO
            WHERE x.LOOM_NO = ? AND x.article_no = ?
            """
            cursor.execute(query, (str(loom_no), article_no))
            
        row = cursor.fetchone()
        if row and row[0] > 0:
            return {
                "times_run": int(row[0]),
                "historical_avg_pts": round(float(row[1]), 2),
                "historical_best_pts": round(float(row[2]), 2),
                "historical_worst_pts": round(float(row[3]), 2),
                "pct_grade_b": round(float(row[4] if row[4] is not None else 0.0), 2),
                "note": "Loom has ran this article historically."
            }
        return {
            "times_run": 0,
            "historical_avg_pts": -1,
            "pct_grade_b": -1,
            "note": "No prior article history available for this loom-article combination."
        }
    finally:
        conn.close()

def get_defect_history(loom_no: str, limit: int = 5):
    """Tool 5: Queries for the most frequent weaving defects produced by this loom."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        if USE_REAL_DB:
            query = """
            SELECT * FROM (
                SELECT B.DEF_CODE, MAX(A.DEF_DESC) as def_name, COUNT(*) as frequency
                FROM DETAIL D
                JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                WHERE TO_CHAR(D.LOOM_NO) = :1 AND A.PS = 'WEAVING'
                GROUP BY B.DEF_CODE
                ORDER BY frequency DESC
            ) WHERE ROWNUM <= :2
            """
            cursor.execute(query, (str(loom_no), limit))
        else:
            query = """
            SELECT B.DEF_CODE, MAX(A.DEF_DESC) as def_name, COUNT(*) as frequency
            FROM DETAIL D
            JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
            JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
            WHERE CAST(D.LOOM_NO AS VARCHAR(50)) = ? AND A.PS = 'WEAVING'
            GROUP BY B.DEF_CODE
            ORDER BY frequency DESC
            LIMIT ?
            """
            cursor.execute(query, (str(loom_no), limit))
            
        rows = cursor.fetchall()
        return [{"def_code": r[0], "name": r[1], "frequency": int(r[2])} for r in rows]
    finally:
        conn.close()

def get_alternative_looms(loom_no: str, article_no: str, limit: int = 3):
    """Tool 6: Finds the 3 healthiest available looms that have successfully run this article before."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Find looms that run this article, ranked by lowest avg weaving points, excluding current loom
        if USE_REAL_DB:
            query = """
             SELECT * FROM (
                SELECT 
                    x.LOOM_NO,
                    x.times_run,
                    x.hist_avg_pts,
                    COALESCE(h.avg_eff, 90.0) as recent_eff
                FROM (
                    WITH roll_scores AS (
                        SELECT 
                            D.LOOM_NO,
                            D.LOT_NO                              AS SET_NO,
                            D.ROLL_NO,
                            ROUND(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) / NULLIF(SUM(D.MTR), 0) * 100, 4) AS roll_pts_per_100m
                        FROM DETAIL D
                        JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                        JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                        GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
                    ),
                    set_defect_rates AS (
                        SELECT 
                            LOOM_NO,
                            SET_NO,
                            SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) / COUNT(*) AS roll_defect_rate
                        FROM roll_scores
                        GROUP BY LOOM_NO, SET_NO
                    )
                    SELECT 
                        TO_CHAR(s.LOOMID) as LOOM_NO,
                        COUNT(DISTINCT s.SETNO) as times_run,
                        AVG(y.roll_defect_rate) as hist_avg_pts
                    FROM RPT_DAILY_LOOM_SUMMARY s
                    JOIN set_defect_rates y ON TO_CHAR(s.LOOMID) = TO_CHAR(y.LOOM_NO) AND s.SETNO = y.SET_NO
                    WHERE s.QLTYCODE = :1 AND TO_CHAR(s.LOOMID) != :2
                    GROUP BY TO_CHAR(s.LOOMID)
                ) x
                LEFT JOIN (
                    -- Recent efficiency rolling average
                    SELECT TO_CHAR(LOOMID) as LOOM_NO, AVG(AVGEFF) as avg_eff
                    FROM RPT_DAILY_LOOM_SUMMARY
                    WHERE DATE_OF_REPORT >= SYSDATE - 30
                    GROUP BY TO_CHAR(LOOMID)
                ) h ON x.LOOM_NO = h.LOOM_NO
                ORDER BY x.hist_avg_pts ASC
            ) WHERE ROWNUM <= :3
            """
            cursor.execute(query, (article_no, str(loom_no), limit))
        else:
            # SQLite query
            query = """
            SELECT 
                x.LOOM_NO,
                x.times_run,
                x.hist_avg_pts,
                COALESCE(h.avg_eff, 90.0) as recent_eff
            FROM (
                WITH roll_scores AS (
                    SELECT 
                        D.LOOM_NO,
                        D.LOT_NO                              AS SET_NO,
                        D.ROLL_NO,
                        (CAST(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS REAL) / NULLIF(SUM(D.MTR), 0)) * 100.0 AS roll_pts_per_100m
                    FROM DETAIL D
                    JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                    JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                    GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
                ),
                set_defect_rates AS (
                    SELECT 
                        LOOM_NO,
                        SET_NO,
                        CAST(SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS roll_defect_rate
                    FROM roll_scores
                    GROUP BY LOOM_NO, SET_NO
                )
                SELECT 
                    CAST(s.LOOMID AS VARCHAR(50)) as LOOM_NO,
                    COUNT(DISTINCT s.SETNO) as times_run,
                    AVG(y.roll_defect_rate) as hist_avg_pts
                FROM RPT_DAILY_LOOM_SUMMARY s
                JOIN set_defect_rates y ON CAST(s.LOOMID AS VARCHAR(50)) = CAST(y.LOOM_NO AS VARCHAR(50)) AND s.SETNO = y.SET_NO
                WHERE s.QLTYCODE = ? AND CAST(s.LOOMID AS VARCHAR(50)) != ?
                GROUP BY s.LOOMID
            ) x
            LEFT JOIN (
                SELECT CAST(LOOMID AS VARCHAR(50)) as LOOM_NO, AVG(AVGEFF) as avg_eff
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE DATE_OF_REPORT >= date('now', '-30 days')
                GROUP BY LOOMID
            ) h ON x.LOOM_NO = h.LOOM_NO
            ORDER BY x.hist_avg_pts ASC
            LIMIT ?
            """
            cursor.execute(query, (article_no, str(loom_no), limit))
            
        rows = cursor.fetchall()
        return [{
            "loom_no": int(r[0]),
            "times_run_article": int(r[1]),
            "article_hist_avg_pts": round(float(r[2]), 2),
            "avg_eff": round(float(r[3]), 2)
        } for r in rows]
    finally:
        conn.close()

def fetch_training_data():
    """Queries all completed set runs for training the model (Query 3 in Spec)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # SQL matches the full training join
        if USE_REAL_DB:
            query = """
            WITH roll_scores AS (
                SELECT 
                    D.LOOM_NO,
                    D.LOT_NO                              AS SET_NO,
                    D.ROLL_NO,
                    SUM(D.MTR)                            AS roll_meters,
                    SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS roll_weaving_pts_raw,
                    ROUND(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) / NULLIF(SUM(D.MTR), 0) * 100, 4) AS roll_pts_per_100m
                FROM DETAIL D
                JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                WHERE D.TR_DATE >= ADD_MONTHS(SYSDATE, -5)
                GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
            ),
            inspection_y AS (
                SELECT 
                    LOOM_NO,
                    SET_NO,
                    COUNT(*) AS total_rolls,
                    SUM(roll_meters) AS total_meters,
                    SUM(roll_weaving_pts_raw) AS weaving_points_raw,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS grade_b_rolls,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) / COUNT(*) AS weaving_pts_per_100m,
                    CASE WHEN (SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) / COUNT(*)) > 0.10 THEN 'B' ELSE 'A' END AS weaving_grade
                FROM roll_scores
                GROUP BY LOOM_NO, SET_NO
            ),
            inz_x AS (
                SELECT
                    TO_CHAR(LOOMID)         AS LOOM_NO,
                    SETNO                   AS SET_NO,
                    MAX(QLTYCODE)           AS article_no,
                    MAX(BEAMNO)             AS beam_no,
                    MIN(DATE_OF_REPORT)     AS set_start_date,
                    MAX(DATE_OF_REPORT)     AS set_end_date,
                    COUNT(DISTINCT DATE_OF_REPORT) AS days_running,
                    AVG(AVGEFF)             AS avg_eff,
                    MAX(STDEFF) - AVG(AVGEFF) AS eff_deviation,
                    AVG(AVGRPM)             AS avg_rpm,
                    MAX(STDRPM) - AVG(AVGRPM) AS rpm_deviation,
                    SUM(RUNTIME)            AS total_runtime,
                    SUM(WPC)                AS warp_break_count,
                    SUM(WPD)                AS warp_break_duration,
                    SUM(WPMND)              AS warp_mending,
                    SUM(WFC)                AS weft_break_count,
                    SUM(WFD)                AS weft_break_duration,
                    SUM(WFMND)              AS weft_mending,
                    SUM(LNC)                AS ln_count,
                    SUM(LND)                AS ln_duration,
                    SUM(OSC)                AS os_count,
                    SUM(GREATEST(OSD, 0))   AS os_duration,
                    SUM(POC)                AS po_count,
                    SUM(GREATEST(POD, 0))   AS po_duration,
                    SUM(LNG1C) AS lng1_count,  SUM(LNG1D) AS lng1_duration,
                    SUM(LNG2C) AS lng2_count,  SUM(LNG2D) AS lng2_duration,
                    SUM(LNG3C) AS lng3_count,  SUM(LNG3D) AS lng3_duration,
                    SUM(LNG4C) AS lng4_count,  SUM(LNG4D) AS lng4_duration,
                    SUM(LNG5C) AS lng5_count,  SUM(LNG5D) AS lng5_duration,
                    SUM(LNG6C) AS lng6_count,  SUM(LNG6D) AS lng6_duration,
                    SUM(LNG7C) AS lng7_count,  SUM(LNG7D) AS lng7_duration,
                    MAX(PICKS_PER_INCH)     AS picks_per_inch,
                    MAX(BEAMLENGTH)         AS beam_length,
                    MAX(TOTALENDS)          AS total_ends,
                    MAX(CONTRACTION)        AS contraction
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE DATE_OF_REPORT >= ADD_MONTHS(SYSDATE, -5)
                GROUP BY TO_CHAR(LOOMID), SETNO
            ),
            article_loom_history AS (
                SELECT
                    x.LOOM_NO,
                    x.article_no,
                    COUNT(*)                        AS times_run,
                    AVG(y.weaving_pts_per_100m)     AS hist_avg_pts,
                    SUM(CASE WHEN y.weaving_grade = 'B' THEN 1 ELSE 0 END) / COUNT(*) AS pct_grade_b
                FROM inz_x x
                JOIN inspection_y y ON x.LOOM_NO = TO_CHAR(y.LOOM_NO) AND x.SET_NO = y.SET_NO
                GROUP BY x.LOOM_NO, x.article_no
            )
            SELECT
                y.LOOM_NO,
                y.SET_NO,
                y.total_rolls,
                y.total_meters,
                y.weaving_points_raw,
                y.weaving_pts_per_100m,
                y.weaving_grade,
                x.article_no,
                x.set_start_date,
                x.set_end_date,
                x.avg_eff,          x.eff_deviation,
                x.avg_rpm,          x.rpm_deviation,
                x.total_runtime,    x.days_running,
                x.warp_break_count, x.warp_break_duration, x.warp_mending,
                x.weft_break_count, x.weft_break_duration, x.weft_mending,
                x.ln_count,         x.ln_duration,
                x.os_count,         x.os_duration,
                x.po_count,         x.po_duration,
                x.lng1_count, x.lng1_duration,
                x.lng2_count, x.lng2_duration,
                x.lng3_count, x.lng3_duration,
                x.lng4_count, x.lng4_duration,
                x.lng5_count, x.lng5_duration,
                x.lng6_count, x.lng6_duration,
                x.lng7_count, x.lng7_duration,
                x.picks_per_inch,
                x.beam_length,
                x.total_ends,
                x.contraction,
                COALESCE(h.times_run, 0)       AS article_loom_times_run,
                COALESCE(h.hist_avg_pts, -1)   AS article_loom_hist_avg_pts,
                COALESCE(h.pct_grade_b, -1)    AS article_loom_pct_grade_b
            FROM inspection_y  y
            JOIN inz_x         x ON TO_CHAR(x.LOOM_NO) = TO_CHAR(y.LOOM_NO) AND x.SET_NO = y.SET_NO
            LEFT JOIN article_loom_history h ON h.LOOM_NO = TO_CHAR(y.LOOM_NO) AND h.article_no = x.article_no
            ORDER BY y.LOOM_NO, y.SET_NO
            """
            cursor.execute(query)
        else:
            # SQLite does not support ADD_MONTHS or GREATEST directly in standard SQL without custom functions.
            # We adapt the SQL for SQLite.
            query = """
            WITH roll_scores AS (
                SELECT 
                    D.LOOM_NO,
                    D.LOT_NO                              AS SET_NO,
                    D.ROLL_NO,
                    SUM(D.MTR)                            AS roll_meters,
                    SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS roll_weaving_pts_raw,
                    (CAST(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS REAL) / NULLIF(SUM(D.MTR), 0)) * 100.0 AS roll_pts_per_100m
                FROM DETAIL D
                JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                WHERE D.TR_DATE >= date('now', '-5 months')
                GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
            ),
            inspection_y AS (
                SELECT 
                    LOOM_NO,
                    SET_NO,
                    COUNT(*) AS total_rolls,
                    SUM(roll_meters) AS total_meters,
                    SUM(roll_weaving_pts_raw) AS weaving_points_raw,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS grade_b_rolls,
                    CAST(SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS weaving_pts_per_100m,
                    CASE WHEN (CAST(SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*)) > 0.10 THEN 'B' ELSE 'A' END AS weaving_grade
                FROM roll_scores
                GROUP BY LOOM_NO, SET_NO
            ),
            inz_x AS (
                SELECT
                    CAST(LOOMID AS VARCHAR(50))         AS LOOM_NO,
                    SETNO                   AS SET_NO,
                    MAX(QLTYCODE)           AS article_no,
                    MAX(BEAMNO)             AS beam_no,
                    MIN(DATE_OF_REPORT)     AS set_start_date,
                    MAX(DATE_OF_REPORT)     AS set_end_date,
                    COUNT(DISTINCT DATE_OF_REPORT) AS days_running,
                    AVG(AVGEFF)             AS avg_eff,
                    MAX(STDEFF) - AVG(AVGEFF) AS eff_deviation,
                    AVG(AVGRPM)             AS avg_rpm,
                    MAX(STDRPM) - AVG(AVGRPM) AS rpm_deviation,
                    SUM(RUNTIME)            AS total_runtime,
                    SUM(WPC)                AS warp_break_count,
                    SUM(WPD)                AS warp_break_duration,
                    SUM(WPMND)              AS warp_mending,
                    SUM(WFC)                AS weft_break_count,
                    SUM(WFD)                AS weft_break_duration,
                    SUM(WFMND)              AS weft_mending,
                    SUM(LNC)                AS ln_count,
                    SUM(LND)                AS ln_duration,
                    SUM(OSC)                AS os_count,
                    SUM(CASE WHEN OSD > 0 THEN OSD ELSE 0 END)   AS os_duration,
                    SUM(POC)                AS po_count,
                    SUM(CASE WHEN POD > 0 THEN POD ELSE 0 END)   AS po_duration,
                    SUM(LNG1C) AS lng1_count,  SUM(LNG1D) AS lng1_duration,
                    SUM(LNG2C) AS lng2_count,  SUM(LNG2D) AS lng2_duration,
                    SUM(LNG3C) AS lng3_count,  SUM(LNG3D) AS lng3_duration,
                    SUM(LNG4C) AS lng4_count,  SUM(LNG4D) AS lng4_duration,
                    SUM(LNG5C) AS lng5_count,  SUM(LNG5D) AS lng5_duration,
                    SUM(LNG6C) AS lng6_count,  SUM(LNG6D) AS lng6_duration,
                    SUM(LNG7C) AS lng7_count,  SUM(LNG7D) AS lng7_duration,
                    MAX(PICKS_PER_INCH)     AS picks_per_inch,
                    MAX(BEAMLENGTH)         AS beam_length,
                    MAX(TOTALENDS)          AS total_ends,
                    MAX(CONTRACTION)        AS contraction
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE DATE_OF_REPORT >= date('now', '-5 months')
                GROUP BY LOOMID, SETNO
            ),
            article_loom_history AS (
                SELECT
                    x.LOOM_NO,
                    x.article_no,
                    COUNT(*)                        AS times_run,
                    AVG(y.weaving_pts_per_100m)     AS hist_avg_pts,
                    CAST(SUM(CASE WHEN y.weaving_grade = 'B' THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS pct_grade_b
                FROM inz_x x
                JOIN inspection_y y ON x.LOOM_NO = CAST(y.LOOM_NO AS VARCHAR(50)) AND x.SET_NO = y.SET_NO
                GROUP BY x.LOOM_NO, x.article_no
            )
            SELECT
                y.LOOM_NO,
                y.SET_NO,
                y.total_rolls,
                y.total_meters,
                y.weaving_points_raw,
                y.weaving_pts_per_100m,
                y.weaving_grade,
                x.article_no,
                x.set_start_date,
                x.set_end_date,
                x.avg_eff,          x.eff_deviation,
                x.avg_rpm,          x.rpm_deviation,
                x.total_runtime,    x.days_running,
                x.warp_break_count, x.warp_break_duration, x.warp_mending,
                x.weft_break_count, x.weft_break_duration, x.weft_mending,
                x.ln_count,         x.ln_duration,
                x.os_count,         x.os_duration,
                x.po_count,         x.po_duration,
                x.lng1_count, x.lng1_duration,
                x.lng2_count, x.lng2_duration,
                x.lng3_count, x.lng3_duration,
                x.lng4_count, x.lng4_duration,
                x.lng5_count, x.lng5_duration,
                x.lng6_count, x.lng6_duration,
                x.lng7_count, x.lng7_duration,
                x.picks_per_inch,
                x.beam_length,
                x.total_ends,
                x.contraction,
                COALESCE(h.times_run, 0)       AS article_loom_times_run,
                COALESCE(h.hist_avg_pts, -1)   AS article_loom_hist_avg_pts,
                COALESCE(h.pct_grade_b, -1)    AS article_loom_pct_grade_b
            FROM inspection_y  y
            JOIN inz_x         x ON CAST(x.LOOM_NO AS VARCHAR(50)) = CAST(y.LOOM_NO AS VARCHAR(50)) AND x.SET_NO = y.SET_NO
            LEFT JOIN article_loom_history h ON h.LOOM_NO = CAST(y.LOOM_NO AS VARCHAR(50)) AND h.article_no = x.article_no
            ORDER BY y.LOOM_NO, y.SET_NO
            """
            cursor.execute(query)
            
        rows = cursor.fetchall()
        cols = [d[0] for d in cursor.description]
        import pandas as pd
        df = pd.DataFrame(rows, columns=cols)
        df.columns = df.columns.str.lower()
        return df
    finally:
        conn.close()

def get_active_sets_and_looms():
    """Helper to return a list of active sets, articles, and looms for frontend form setup."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Get active looms
        if USE_REAL_DB:
            cursor.execute("SELECT DISTINCT TO_CHAR(LOOMID) FROM RPT_DAILY_LOOM_SUMMARY ORDER BY 1")
        else:
            cursor.execute("SELECT DISTINCT LOOMID FROM RPT_DAILY_LOOM_SUMMARY ORDER BY 1")
        looms = [str(r[0]) for r in cursor.fetchall()]
        
        # Get active articles
        cursor.execute("SELECT DISTINCT QLTYCODE FROM RPT_DAILY_LOOM_SUMMARY WHERE QLTYCODE IS NOT NULL ORDER BY QLTYCODE")
        articles = [str(r[0]) for r in cursor.fetchall()]
        
        # Get latest 200 sets with their article codes
        if USE_REAL_DB:
            cursor.execute("""
                SELECT SETNO, QLTYCODE FROM (
                    SELECT SETNO, MAX(QLTYCODE) AS QLTYCODE, MAX(DATE_OF_REPORT) AS MAX_DATE
                    FROM RPT_DAILY_LOOM_SUMMARY
                    WHERE SETNO IS NOT NULL
                    GROUP BY SETNO
                    ORDER BY 3 DESC
                ) WHERE ROWNUM <= 200
            """)
        else:
            cursor.execute("""
                SELECT SETNO, MAX(QLTYCODE) AS QLTYCODE, MAX(DATE_OF_REPORT) AS MAX_DATE
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE SETNO IS NOT NULL
                GROUP BY SETNO
                ORDER BY 3 DESC
                LIMIT 200
            """)
        sets = [{"set_no": str(r[0]), "article_no": str(r[1])} for r in cursor.fetchall()]
        
        return {"looms": looms, "sets": sets, "articles": articles}
    finally:
        conn.close()

def get_set_looms_summary(set_no: str):
    """Finds all looms that ran a given set and aggregates their performance metrics."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if USE_REAL_DB:
            query = """
            SELECT 
                TO_CHAR(LOOMID) AS loom_id,
                MAX(QLTYCODE) AS article_no,
                MAX(BEAMNO) AS beam_no,
                COUNT(*) AS days_run,
                AVG(AVGEFF) AS avg_eff,
                SUM(WPC) AS total_warp_breaks,
                SUM(WFC) AS total_weft_breaks,
                AVG(AVGRPM) AS avg_rpm,
                SUM(RUNTIME) AS total_runtime
            FROM RPT_DAILY_LOOM_SUMMARY
            WHERE SETNO = :1
            GROUP BY LOOMID
            ORDER BY loom_id
            """
            cursor.execute(query, (set_no,))
        else:
            query = """
            SELECT 
                CAST(LOOMID AS VARCHAR(50)) AS loom_id,
                MAX(QLTYCODE) AS article_no,
                MAX(BEAMNO) AS beam_no,
                COUNT(*) AS days_run,
                AVG(AVGEFF) AS avg_eff,
                SUM(WPC) AS total_warp_breaks,
                SUM(WFC) AS total_weft_breaks,
                AVG(AVGRPM) AS avg_rpm,
                SUM(RUNTIME) AS total_runtime
            FROM RPT_DAILY_LOOM_SUMMARY
            WHERE SETNO = ?
            GROUP BY LOOMID
            ORDER BY loom_id
            """
            cursor.execute(query, (set_no,))
            
        rows = cursor.fetchall()
        result = []
        for r in rows:
            result.append({
                "loom_id": str(r[0]),
                "article_no": str(r[1]),
                "beam_no": str(r[2]),
                "days_run": int(r[3]),
                "avg_eff": round(float(r[4]), 2) if r[4] is not None else 0.0,
                "total_warp_breaks": int(r[5]) if r[5] is not None else 0,
                "total_weft_breaks": int(r[6]) if r[6] is not None else 0,
                "avg_rpm": round(float(r[7]), 1) if r[7] is not None else 0.0,
                "total_runtime": round(float(r[8]), 1) if r[8] is not None else 0.0
            })
        return result
    finally:
        conn.close()

def get_loom_set_daily_history(set_no: str, loom_id: str):
    """Retrieves the daily reports for a specific loom running a specific set."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if USE_REAL_DB:
            query = """
            SELECT 
                TO_CHAR(DATE_OF_REPORT, 'YYYY-MM-DD') AS report_date,
                AVGEFF AS eff,
                WPC AS warp_breaks,
                WFC AS weft_breaks,
                AVGRPM AS rpm,
                RUNTIME AS runtime,
                OSC AS operator_stops,
                LNC AS mechanical_stops
            FROM RPT_DAILY_LOOM_SUMMARY
            WHERE SETNO = :1 AND TO_CHAR(LOOMID) = :2
            ORDER BY DATE_OF_REPORT ASC
            """
            cursor.execute(query, (set_no, str(loom_id)))
        else:
            query = """
            SELECT 
                DATE_OF_REPORT AS report_date,
                AVGEFF AS eff,
                WPC AS warp_breaks,
                WFC AS weft_breaks,
                AVGRPM AS rpm,
                RUNTIME AS runtime,
                OSC AS operator_stops,
                LNC AS mechanical_stops
            FROM RPT_DAILY_LOOM_SUMMARY
            WHERE SETNO = ? AND CAST(LOOMID AS VARCHAR(50)) = ?
            ORDER BY DATE_OF_REPORT ASC
            """
            cursor.execute(query, (set_no, str(loom_id)))
            
        rows = cursor.fetchall()
        result = []
        for r in rows:
            result.append({
                "date": str(r[0]),
                "efficiency": round(float(r[1]), 2) if r[1] is not None else 0.0,
                "warp_breaks": int(r[2]) if r[2] is not None else 0,
                "weft_breaks": int(r[3]) if r[3] is not None else 0,
                "rpm": round(float(r[4]), 1) if r[4] is not None else 0.0,
                "runtime": round(float(r[5]), 2) if r[5] is not None else 0.0,
                "operator_stops": int(r[6]) if r[6] is not None else 0,
                "mechanical_stops": int(r[7]) if r[7] is not None else 0
            })
        return result
    finally:
        conn.close()

def get_article_looms_summary(article_no: str):
    """Finds all looms that have run a specific article and retrieves their aggregated performance metrics."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if USE_REAL_DB:
            query = """
            WITH roll_scores AS (
                SELECT 
                    D.LOOM_NO,
                    D.LOT_NO                              AS SET_NO,
                    D.ROLL_NO,
                    ROUND(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) / NULLIF(SUM(D.MTR), 0) * 100, 4) AS roll_pts_per_100m
                FROM DETAIL D
                JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
            ),
            set_defect_rates AS (
                SELECT 
                    LOOM_NO,
                    SET_NO,
                    COUNT(*) AS total_rolls,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS grade_b_rolls,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) / COUNT(*) AS roll_defect_rate
                FROM roll_scores
                GROUP BY LOOM_NO, SET_NO
            ),
            loom_article_sets AS (
                SELECT SETNO AS SET_NO, TO_CHAR(LOOMID) AS LOOM_NO, MAX(QLTYCODE) AS article_no
                FROM RPT_DAILY_LOOM_SUMMARY
                GROUP BY SETNO, TO_CHAR(LOOMID)
            ),
            summary_stats AS (
                SELECT 
                    x.LOOM_NO,
                    COUNT(y.SET_NO)                        AS times_run,
                    AVG(y.roll_defect_rate)         AS hist_avg_pts,
                    SUM(CASE WHEN y.roll_defect_rate > 0.10 THEN 1 ELSE 0 END) / NULLIF(COUNT(y.SET_NO), 0) AS pct_grade_b
                FROM loom_article_sets x
                LEFT JOIN set_defect_rates y
                    ON x.LOOM_NO = TO_CHAR(y.LOOM_NO)
                   AND x.SET_NO  = y.SET_NO
                WHERE x.article_no = :1
                GROUP BY x.LOOM_NO
            ),
            daily_stats AS (
                SELECT 
                    TO_CHAR(LOOMID) AS LOOM_NO,
                    AVG(AVGEFF) AS avg_eff,
                    AVG(WPC) AS avg_warp_breaks,
                    AVG(WFC) AS avg_weft_breaks,
                    AVG(AVGRPM) AS avg_rpm
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE QLTYCODE = :2
                GROUP BY LOOMID
            )
            SELECT 
                s.LOOM_NO,
                s.times_run,
                s.hist_avg_pts,
                s.pct_grade_b,
                d.avg_eff,
                d.avg_warp_breaks,
                d.avg_weft_breaks,
                d.avg_rpm
            FROM summary_stats s
            JOIN daily_stats d ON s.LOOM_NO = d.LOOM_NO
            ORDER BY s.LOOM_NO
            """
            cursor.execute(query, (article_no, article_no))
        else:
            query = """
            WITH roll_scores AS (
                SELECT 
                    D.LOOM_NO,
                    D.LOT_NO                              AS SET_NO,
                    D.ROLL_NO,
                    (CAST(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS REAL) / NULLIF(SUM(D.MTR), 0)) * 100.0 AS roll_pts_per_100m
                FROM DETAIL D
                JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
                JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
                GROUP BY D.LOOM_NO, D.LOT_NO, D.ROLL_NO
            ),
            set_defect_rates AS (
                SELECT 
                    LOOM_NO,
                    SET_NO,
                    COUNT(*) AS total_rolls,
                    SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS grade_b_rolls,
                    CAST(SUM(CASE WHEN roll_pts_per_100m > 5.0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS roll_defect_rate
                FROM roll_scores
                GROUP BY LOOM_NO, SET_NO
            ),
            loom_article_sets AS (
                SELECT SETNO AS SET_NO, CAST(LOOMID AS VARCHAR(50)) AS LOOM_NO, MAX(QLTYCODE) AS article_no
                FROM RPT_DAILY_LOOM_SUMMARY
                GROUP BY SETNO, LOOMID
            ),
            summary_stats AS (
                SELECT 
                    x.LOOM_NO,
                    COUNT(y.SET_NO)                        AS times_run,
                    AVG(y.roll_defect_rate)         AS hist_avg_pts,
                    CAST(SUM(CASE WHEN y.roll_defect_rate > 0.10 THEN 1 ELSE 0 END) AS REAL) / NULLIF(COUNT(y.SET_NO), 0) AS pct_grade_b
                FROM loom_article_sets x
                LEFT JOIN set_defect_rates y
                    ON x.LOOM_NO = CAST(y.LOOM_NO AS VARCHAR(50))
                   AND x.SET_NO  = y.SET_NO
                WHERE x.article_no = ?
                GROUP BY x.LOOM_NO
            ),
            daily_stats AS (
                SELECT 
                    CAST(LOOMID AS VARCHAR(50)) AS LOOM_NO,
                    AVG(AVGEFF) AS avg_eff,
                    AVG(WPC) AS avg_warp_breaks,
                    AVG(WFC) AS avg_weft_breaks,
                    AVG(AVGRPM) AS avg_rpm
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE QLTYCODE = ?
                GROUP BY LOOMID
            )
            SELECT 
                s.LOOM_NO,
                s.times_run,
                s.hist_avg_pts,
                s.pct_grade_b,
                d.avg_eff,
                d.avg_warp_breaks,
                d.avg_weft_breaks,
                d.avg_rpm
            FROM summary_stats s
            JOIN daily_stats d ON s.LOOM_NO = d.LOOM_NO
            ORDER BY s.LOOM_NO
            """
            cursor.execute(query, (article_no, article_no))
            
        rows = cursor.fetchall()
        result = []
        for r in rows:
            result.append({
                "loom_id": str(r[0]),
                "times_run": int(r[1]),
                "historical_avg_pts": round(float(r[2]), 4) if r[2] is not None else 0.0,
                "pct_grade_b": round(float(r[3]), 4) if r[3] is not None else 0.0,
                "avg_eff": round(float(r[4]), 2) if r[4] is not None else 0.0,
                "avg_warp_breaks": round(float(r[5]), 2) if r[5] is not None else 0.0,
                "avg_weft_breaks": round(float(r[6]), 2) if r[6] is not None else 0.0,
                "avg_rpm": round(float(r[7]), 1) if r[7] is not None else 0.0
            })
        return result
    finally:
        conn.close()

def get_latest_set_for_article(article_no: str):
    """Finds the latest set number that was run for a given article."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if USE_REAL_DB:
            query = """
            SELECT * FROM (
                SELECT SETNO 
                FROM RPT_DAILY_LOOM_SUMMARY 
                WHERE QLTYCODE = :1
                ORDER BY DATE_OF_REPORT DESC
            ) WHERE ROWNUM <= 1
            """
            cursor.execute(query, (article_no,))
        else:
            query = """
            SELECT SETNO 
            FROM RPT_DAILY_LOOM_SUMMARY 
            WHERE QLTYCODE = ?
            ORDER BY DATE_OF_REPORT DESC
            LIMIT 1
            """
            cursor.execute(query, (article_no,))
        row = cursor.fetchone()
        return str(row[0]) if row else None
    finally:
        conn.close()

def get_db_statistics():
    """Helper to get stats of the DB for diagnostic viewer."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        stats = {}
        for table in ['RPT_DAILY_LOOM_SUMMARY', 'DETAIL', 'DTL', 'DEFECT_SETUP']:
            try:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                stats[table] = cursor.fetchone()[0]
            except Exception:
                stats[table] = "Error/Not Found"
        stats["database_type"] = "Oracle 11.2 (Thick Mode)" if USE_REAL_DB else "SQLite Simulated"
        return stats
    finally:
        conn.close()

def get_loom_features(loom_no: str, limit: int = 7):
    """Fetches rolling average of all training features across the last N sets on this loom."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Step 1: Find the last N completed sets for this loom
        if USE_REAL_DB:
            query_sets = """
            SELECT * FROM (
                SELECT DISTINCT SETNO, MAX(DATE_OF_REPORT) as end_date
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE TO_CHAR(LOOMID) = :1
                GROUP BY SETNO
                ORDER BY end_date DESC
            ) WHERE ROWNUM <= :2
            """
            cursor.execute(query_sets, (str(loom_no), limit))
        else:
            query_sets = """
            SELECT DISTINCT SETNO, MAX(DATE_OF_REPORT) as end_date
            FROM RPT_DAILY_LOOM_SUMMARY
            WHERE CAST(LOOMID AS VARCHAR(50)) = ?
            GROUP BY SETNO
            ORDER BY end_date DESC
            LIMIT ?
            """
            cursor.execute(query_sets, (str(loom_no), limit))
            
        sets = [r[0] for r in cursor.fetchall()]
        
        # Default features dictionary if no sets found
        default_feats = {
            'avg_eff': 90.0, 'eff_deviation': 1.0,
            'avg_rpm': 550.0, 'rpm_deviation': 5.0,
            'total_runtime': 120.0, 'days_running': 5.0,
            'warp_break_count': 10.0, 'warp_break_duration': 25.0, 'warp_mending': 12.0,
            'weft_break_count': 5.0, 'weft_break_duration': 10.0, 'weft_mending': 4.0,
            'ln_count': 2.0, 'ln_duration': 20.0,
            'os_count': 8.0, 'os_duration': 40.0,
            'po_count': 1.0, 'po_duration': 15.0,
            'lng1_count': 0.0, 'lng1_duration': 0.0,
            'lng2_count': 0.0, 'lng2_duration': 0.0,
            'lng3_count': 0.0, 'lng3_duration': 0.0,
            'lng4_count': 0.0, 'lng4_duration': 0.0,
            'lng5_count': 0.0, 'lng5_duration': 0.0,
            'lng6_count': 0.0, 'lng6_duration': 0.0,
            'lng7_count': 0.0, 'lng7_duration': 0.0
        }
        
        if not sets:
            return default_feats
            
        # Step 2: Query and aggregate all features for these sets
        set_placeholders = ", ".join([f":{i+1}" if USE_REAL_DB else "?" for i in range(len(sets))])
        
        if USE_REAL_DB:
            query = f"""
            SELECT 
                AVG(avg_eff), AVG(eff_deviation), AVG(avg_rpm), AVG(rpm_deviation),
                AVG(total_runtime), AVG(days_running),
                AVG(warp_break_count), AVG(warp_break_duration), AVG(warp_mending),
                AVG(weft_break_count), AVG(weft_break_duration), AVG(weft_mending),
                AVG(ln_count), AVG(ln_duration), AVG(os_count), AVG(os_duration),
                AVG(po_count), AVG(po_duration),
                AVG(lng1_count), AVG(lng1_duration), AVG(lng2_count), AVG(lng2_duration),
                AVG(lng3_count), AVG(lng3_duration), AVG(lng4_count), AVG(lng4_duration),
                AVG(lng5_count), AVG(lng5_duration), AVG(lng6_count), AVG(lng6_duration),
                AVG(lng7_count), AVG(lng7_duration)
            FROM (
                SELECT 
                    SETNO,
                    AVG(AVGEFF)          AS avg_eff,
                    MAX(STDEFF) - AVG(AVGEFF) AS eff_deviation,
                    AVG(AVGRPM)          AS avg_rpm,
                    MAX(STDRPM) - AVG(AVGRPM) AS rpm_deviation,
                    SUM(RUNTIME)         AS total_runtime,
                    COUNT(DISTINCT DATE_OF_REPORT) AS days_running,
                    SUM(WPC)             AS warp_break_count,
                    SUM(WPD)             AS warp_break_duration,
                    SUM(WPMND)           AS warp_mending,
                    SUM(WFC)             AS weft_break_count,
                    SUM(WFD)             AS weft_break_duration,
                    SUM(WFMND)           AS weft_mending,
                    SUM(LNC)             AS ln_count,
                    SUM(LND)             AS ln_duration,
                    SUM(OSC)             AS os_count,
                    SUM(GREATEST(OSD, 0)) AS os_duration,
                    SUM(POC)             AS po_count,
                    SUM(GREATEST(POD, 0)) AS po_duration,
                    SUM(LNG1C) AS lng1_count, SUM(LNG1D) AS lng1_duration,
                    SUM(LNG2C) AS lng2_count, SUM(LNG2D) AS lng2_duration,
                    SUM(LNG3C) AS lng3_count, SUM(LNG3D) AS lng3_duration,
                    SUM(LNG4C) AS lng4_count, SUM(LNG4D) AS lng4_duration,
                    SUM(LNG5C) AS lng5_count, SUM(LNG5D) AS lng5_duration,
                    SUM(LNG6C) AS lng6_count, SUM(LNG6D) AS lng6_duration,
                    SUM(LNG7C) AS lng7_count, SUM(LNG7D) AS lng7_duration
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE SETNO IN ({set_placeholders}) AND TO_CHAR(LOOMID) = :loom_val
                GROUP BY SETNO
            )
            """
            binds = {f"{i+1}": val for i, val in enumerate(sets)}
            binds["loom_val"] = str(loom_no)
            cursor.execute(query, binds)
        else:
            query = f"""
            SELECT 
                AVG(avg_eff), AVG(eff_deviation), AVG(avg_rpm), AVG(rpm_deviation),
                AVG(total_runtime), AVG(days_running),
                AVG(warp_break_count), AVG(warp_break_duration), AVG(warp_mending),
                AVG(weft_break_count), AVG(weft_break_duration), AVG(weft_mending),
                AVG(ln_count), AVG(ln_duration), AVG(os_count), AVG(os_duration),
                AVG(po_count), AVG(po_duration),
                AVG(lng1_count), AVG(lng1_duration), AVG(lng2_count), AVG(lng2_duration),
                AVG(lng3_count), AVG(lng3_duration), AVG(lng4_count), AVG(lng4_duration),
                AVG(lng5_count), AVG(lng5_duration), AVG(lng6_count), AVG(lng6_duration),
                AVG(lng7_count), AVG(lng7_duration)
            FROM (
                SELECT 
                    SETNO,
                    AVG(AVGEFF)          AS avg_eff,
                    MAX(STDEFF) - AVG(AVGEFF) AS eff_deviation,
                    AVG(AVGRPM)          AS avg_rpm,
                    MAX(STDRPM) - AVG(AVGRPM) AS rpm_deviation,
                    SUM(RUNTIME)         AS total_runtime,
                    COUNT(DISTINCT DATE_OF_REPORT) AS days_running,
                    SUM(WPC)             AS warp_break_count,
                    SUM(WPD)             AS warp_break_duration,
                    SUM(WPMND)           AS warp_mending,
                    SUM(WFC)             AS weft_break_count,
                    SUM(WFD)             AS weft_break_duration,
                    SUM(WFMND)           AS weft_mending,
                    SUM(LNC)             AS ln_count,
                    SUM(LND)             AS ln_duration,
                    SUM(OSC)             AS os_count,
                    SUM(CASE WHEN OSD > 0 THEN OSD ELSE 0 END) AS os_duration,
                    SUM(POC)             AS po_count,
                    SUM(CASE WHEN POD > 0 THEN POD ELSE 0 END) AS po_duration,
                    SUM(LNG1C) AS lng1_count, SUM(LNG1D) AS lng1_duration,
                    SUM(LNG2C) AS lng2_count, SUM(LNG2D) AS lng2_duration,
                    SUM(LNG3C) AS lng3_count, SUM(LNG3D) AS lng3_duration,
                    SUM(LNG4C) AS lng4_count, SUM(LNG4D) AS lng4_duration,
                    SUM(LNG5C) AS lng5_count, SUM(LNG5D) AS lng5_duration,
                    SUM(LNG6C) AS lng6_count, SUM(LNG6D) AS lng6_duration,
                    SUM(LNG7C) AS lng7_count, SUM(LNG7D) AS lng7_duration
                FROM RPT_DAILY_LOOM_SUMMARY
                WHERE SETNO IN ({set_placeholders}) AND CAST(LOOMID AS VARCHAR(50)) = ?
                GROUP BY SETNO
            )
            """
            params = list(sets)
            params.append(str(loom_no))
            cursor.execute(query, params)
            
        row = cursor.fetchone()
        if row and row[0] is not None:
            # Map columns to output keys
            cols = [
                'avg_eff', 'eff_deviation', 'avg_rpm', 'rpm_deviation',
                'total_runtime', 'days_running',
                'warp_break_count', 'warp_break_duration', 'warp_mending',
                'weft_break_count', 'weft_break_duration', 'weft_mending',
                'ln_count', 'ln_duration', 'os_count', 'os_duration',
                'po_count', 'po_duration',
                'lng1_count', 'lng1_duration', 'lng2_count', 'lng2_duration',
                'lng3_count', 'lng3_duration', 'lng4_count', 'lng4_duration',
                'lng5_count', 'lng5_duration', 'lng6_count', 'lng6_duration',
                'lng7_count', 'lng7_duration'
            ]
            return {cols[idx]: float(val) if val is not None else 0.0 for idx, val in enumerate(row)}
            
        return default_feats
    finally:
        conn.close()

if __name__ == "__main__":
    # If run directly, print stats
    print("Database connection test inside module:")
    print(get_db_statistics())
