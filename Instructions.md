# Retail Store Analytics App - Instructions

## App Functionality
The Retail Store Analytics App is a comprehensive solution designed to monitor, track, and analyze camera feeds in a retail environment using AI and computer vision.

### Key Features:
1. **User and Store Management**: Supports different roles (Admin, Store Manager/User, Employee) with specific permissions. 
2. **Camera Management**: Connect RTSP streams or webcams, assign them to stores, and run them continuously or within specific timeframes.
3. **Computer Vision & Analytics**: Uses YOLO models (YOLOv8/11) to detect people and track movements.
   - **Footfall Analysis**: Counts visitors entering and exiting the store.
   - **Conversion Rate**: Analyzes the percentage of visitors heading to the checkout counter.
   - **Zone Management**: Define specific zones on the camera feed (such as checkout counters or prohibited areas) to monitor counts and violations.
   - **Traffic & Alerts**: Generates real-time alerts when configurable rules are violated (e.g., entering restricted zones).
4. **Data Reporting**: Exports CSV reports for visitor statistics, notifications, category performance, and general analytics.
5. **Live Video Feed**: Provides a live HTTP video feed processed with AI bounding boxes and tracking information.

---

## How to Run Using the `.exe` File

The application (both the frontend React UI and the backend FastAPI server, along with required AI models and databases) is bundled into a single standalone executable file (`RetailStore.exe`). 

### Prerequisites
- A Windows PC.
- No need to install Python, Node.js, or any external libraries to *run* the app. It's fully self-contained.

### Running the Application

1. **Locate the Executable**:
   Find the `RetailStore.exe` file. If you have just compiled it using the build script, it will be located in the `dist` directory (`e:\retail-store\dist\RetailStore.exe`).

2. **Execute the App**:
   Double-click `RetailStore.exe` to run it.
   - A command prompt window will open showing the backend server startup logs.
   - *Note: On the first run or startup, the executable safely extracts the bundled frontend files, databases (`retail_store.db`, `detcount.db`), and AI model weights.*

3. **Access the App in your Browser**:
   Once the console shows that the server has successfully started up, open your preferred web browser (Google Chrome, Microsoft Edge, Firefox).

4. **Navigate to the Dashboard**:
   Type the following address in your browser's URL bar:
   **http://localhost:8000**
   
   - You will be greeted by the application's login screen. You can log in using your Admin or Store account details.

### Troubleshooting and Notes
- **Port 8000**: The backend runs on port 8000. If another application is using this port, `RetailStore.exe` might fail to start. Ensure the port is free.
- **Firewall Prompt**: Windows Defender Firewall might ask for permission to allow the application access to the network (especially for retrieving camera RTSP streams). Click **Allow access**.
- **Closing the App**: To stop the retail application entirely, simply close the command prompt window where `RetailStore.exe` is running, or select it and press `Ctrl + C`.

---

## (Optional) How to Build the `.exe` File
If you modify the source code and need to rebuild the executable:
1. Ensure your Python virtual environment is set up and all dependencies are installed.
2. Ensure you have Node.js installed on your system.
3. Run `nuitka_build.bat` from the root of the project directory.
4. The build process runs Nuitka and takes around 10 to 30 minutes. Once it says "BUILD SUCCESSFUL!", the new `RetailStore.exe` will be ready in the `dist` folder.
