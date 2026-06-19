import database
import agent

def run_verification(limit=15):
    print("Fetching recent completed sets from database within the 112-loom scope...")
    conn = database.get_db_connection()
    cursor = conn.cursor()
    
    # Query random sets that have actual detail/dtl inspection entries
    # and belong to our 112 verified looms.
    if database.USE_REAL_DB:
        query = """
        WITH roll_scores AS (
            SELECT 
                D.LOOM_NO,
                D.LOT_NO AS SET_NO,
                D.ROLL_NO,
                SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) / NULLIF(SUM(D.MTR), 0) * 100 AS roll_pts_per_100m
            FROM DETAIL D
            JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
            JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
            WHERE D.LOOM_NO IS NOT NULL
              AND D.LOT_NO IS NOT NULL
              AND LENGTH(D.LOOM_NO) <= 3
              AND (
                  (D.LOOM_NO >= '301' AND D.LOOM_NO <= '357')
                  OR 
                  (D.LOOM_NO >= '601' AND D.LOOM_NO <= '655')
              )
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
        SELECT * FROM (
            SELECT LOOM_NO, SET_NO, roll_defect_rate AS actual_pts
            FROM set_defect_rates
            ORDER BY DBMS_RANDOM.VALUE
        ) WHERE ROWNUM <= :1
        """
        cursor.execute(query, (limit,))
    else:
        query = """
        WITH roll_scores AS (
            SELECT 
                D.LOOM_NO,
                D.LOT_NO AS SET_NO,
                D.ROLL_NO,
                (CAST(SUM(CASE WHEN A.PS = 'WEAVING' THEN B.POINTS ELSE 0 END) AS REAL) / NULLIF(SUM(D.MTR), 0)) * 100.0 AS roll_pts_per_100m
            FROM DETAIL D
            JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
            JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
            WHERE D.LOOM_NO IS NOT NULL
              AND D.LOT_NO IS NOT NULL
              AND LENGTH(D.LOOM_NO) <= 3
              AND (
                  (D.LOOM_NO >= '301' AND D.LOOM_NO <= '357')
                  OR 
                  (D.LOOM_NO >= '601' AND D.LOOM_NO <= '655')
              )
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
        SELECT LOOM_NO, SET_NO, roll_defect_rate AS actual_pts
        FROM set_defect_rates
        ORDER BY RANDOM()
        LIMIT ?
        """
        cursor.execute(query, (limit,))
        
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        print("No completed sets with inspection data found in database.")
        return
    
    print(f"\nRunning predictions for {len(rows)} random sets and comparing against actual database records...\n")
    print(f"{'SET_NO':<10} | {'LOOM_NO':<8} | {'PRED RATE %':<15} | {'ACTUAL RATE %':<13} | {'DIFF %':<8} | {'PRED GRADE':<10} | {'ACTUAL GRADE':<12} | {'MATCH?'}")
    print("-" * 96)
    
    matches = 0
    for row in rows:
        loom_no = str(row[0])
        set_no = str(row[1])
        actual_pts = float(row[2]) if row[2] is not None else 0.0
        
        try:
            # Run prediction agent
            pred_res = agent.run_agent(loom_no, set_no)
            if pred_res.get("status") == "success":
                pred_pts = pred_res["prediction"]["weaving_pts_per_100m"]
                pred_grade = pred_res["prediction"]["grade"]
                actual_grade = "A" if actual_pts <= 0.10 else "B"
                diff = abs(pred_pts - actual_pts)
                match = "YES" if pred_grade == actual_grade else "NO"
                if match == "YES":
                    matches += 1
                
                print(f"{set_no:<10} | {loom_no:<8} | {pred_pts*100:<15.2f} | {actual_pts*100:<13.2f} | {diff*100:<8.2f} | {pred_grade:<10} | {actual_grade:<12} | {match}")
            else:
                print(f"{set_no:<10} | {loom_no:<8} | Error: Agent execution failed.")
        except Exception as e:
            print(f"{set_no:<10} | {loom_no:<8} | Exception: {e}")
            
    accuracy = (matches / len(rows)) * 100 if len(rows) > 0 else 0
    print("-" * 96)
    print(f"Total Sets Checked: {len(rows)} | Grade Predictions Match: {matches} ({accuracy:.1f}%)")

if __name__ == "__main__":
    run_verification()
