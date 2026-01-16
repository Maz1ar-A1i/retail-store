import { Sliders } from 'lucide-react';

const Settings = () => {
    return (
        <div className="max-w-4xl">
            <header className="mb-8">
                <h2 className="text-3xl font-bold">System Settings</h2>
                <p className="text-gray-400">Configure global application parameters.</p>
            </header>

            <div className="bg-gray-900 border border-gray-800 rounded-xl p-8 text-center py-20">
                <div className="inline-flex p-4 bg-gray-800 rounded-full mb-4 text-gray-400">
                    <Sliders size={32} />
                </div>
                <h3 className="text-xl font-medium mb-2">Configuration Coming Soon</h3>
                <p className="text-gray-400 max-w-md mx-auto">
                    Advanced settings for ROI (Region of Interest) zones, alert thresholds, and email notifications will be available here.
                </p>
                <p className="text-gray-500 text-sm mt-4">For camera management, please use the "Cameras" tab.</p>
            </div>
        </div>
    );
};

export default Settings;
