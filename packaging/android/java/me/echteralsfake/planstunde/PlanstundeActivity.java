package me.echteralsfake.planstunde;

import android.os.Bundle;
import android.util.Log;
import org.kivy.android.PythonActivity;

public final class PlanstundeActivity extends PythonActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        NativeNotifications.attach(this);
        try {
            NativeVault.attach(this);
        } catch (LinkageError failure) {
            // The vault PIN remains available if the native library cannot be loaded.
            Log.w("Planstunde", "Biometric bridge is unavailable");
        }
        super.onCreate(savedInstanceState);
        new DisplayOutline(this).watch();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == NativeNotifications.REQUEST) {
            NativeNotifications.permissionResult();
        }
    }
}
