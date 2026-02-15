
import pandas as pd
import io
import time

def test_excel_gen():
    print("Testing Excel Generation...")
    try:
        # 1. Create Dummy Data
        df = pd.DataFrame({
            'col1': [1, 2, 3],
            'col2': ['a', 'b', 'c']
        })
        
        # 2. Write to BytesIO
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Sheet1', index=False)
        
        # 3. Get value
        val = output.getvalue()
        print(f"Success! Generated {len(val)} bytes.")
        
    except Exception as e:
        print(f"Excel Generation Failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_excel_gen()
