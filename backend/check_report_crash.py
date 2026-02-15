
import pandas as pd
import io
import sqlite3
import traceback

def test_full_report_gen():
    print("Testing Full Report Generation (DB -> Excel)...")
    try:
        conn = sqlite3.connect("detcount.db")
        cursor = conn.cursor()
        
        # 1. Fetch Data (Logic from database.py get_counter_sessions)
        query = """
            SELECT s.id, c.name as cam_name, s.track_id, s.entry_time, s.exit_time, s.duration_seconds
            FROM counter_sessions s
            JOIN cameras c ON s.cam_id = c.id
            ORDER BY s.entry_time DESC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        
        sessions = []
        for r in rows:
            sessions.append({
                "id": r[0],
                "cam_name": r[1],
                "track_id": r[2],
                "entry_time": r[3],
                "exit_time": r[4],
                "duration_seconds": r[5]
            })
        print(f"Fetched {len(sessions)} sessions.")
        
        if not sessions:
            print("No sessions to report.")
            return

        # 2. DataFrame Logic (from server.py)
        df_all = pd.DataFrame(sessions)
        print("DataFrame Columns:", df_all.columns.tolist())
        
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            unique_cams = df_all['cam_name'].unique()
            print(f"Cameras found: {unique_cams}")
            
            for cam_name in unique_cams:
                print(f"Processing sheet for: {cam_name}")
                # Filter
                zone_df = df_all[df_all['cam_name'] == cam_name].copy()
                
                # Prepare Columns
                report_df = zone_df[['cam_name', 'track_id', 'entry_time', 'exit_time', 'duration_seconds']]
                report_df.columns = ['Camera Name', 'Track ID', 'Entry Time', 'Exit Time', 'Duration (s)']
                
                # Write Data
                sheet_name = str(cam_name)[:30] # Excel limits
                report_df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=0)
                
                # Summary Stats
                min_time = zone_df['duration_seconds'].min()
                max_time = zone_df['duration_seconds'].max()
                avg_time = zone_df['duration_seconds'].mean()
                
                summary_df = pd.DataFrame({
                    "Metric": ["Min Session Time", "Max Session Time", "Avg Session Time"],
                    "Value": [min_time, max_time, avg_time]
                })
                
                start_row = len(report_df) + 3
                summary_df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=start_row)
                
        print(f"Success! Generated Excel size: {len(output.getvalue())} bytes")
        
    except Exception as e:
        print("CRASH DETECTED!")
        traceback.print_exc()
    finally:
        if 'conn' in locals(): conn.close()

if __name__ == "__main__":
    test_full_report_gen()
