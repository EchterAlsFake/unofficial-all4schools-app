package org.unofficialall4schools.schulplan;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

public final class MonitoringService extends Service {
    private static final String CHANNEL = "timetable-monitor";
    private static final String STOP = "org.unofficialall4schools.schulplan.STOP_MONITOR";
    private static final int NOTICE = 2;
    private static volatile int state;

    static boolean start(Activity owner, String title, String message, String stopLabel) {
        if (state == 1) {
            return true;
        }
        if (!canShowIndicator(owner.getSystemService(NotificationManager.class))) {
            return false;
        }
        // The intent carries only notification labels. The portal session
        // stays in the already running Python process.
        Intent intent = new Intent(owner, MonitoringService.class)
                .putExtra("title", title).putExtra("message", message).putExtra("stopLabel", stopLabel);
        state = -1;
        try {
            owner.startForegroundService(intent);
            return true;
        } catch (RuntimeException error) {
            state = 0;
            return false;
        }
    }

    static int status() {
        return state;
    }

    static boolean canShowIndicator(NotificationManager manager) {
        if (manager == null || !manager.areNotificationsEnabled()) {
            return false;
        }
        NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
        return channel == null || channel.getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    static void stop(Activity owner) {
        state = 0;
        owner.stopService(new Intent(owner, MonitoringService.class));
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || STOP.equals(intent.getAction()) || state == 0) {
            stopSelf();
            return START_NOT_STICKY;
        }
        String title = intent.getStringExtra("title");
        String message = intent.getStringExtra("message");
        String stopLabel = intent.getStringExtra("stopLabel");
        if (title == null || message == null || stopLabel == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        NotificationChannel channel = new NotificationChannel(CHANNEL, title, NotificationManager.IMPORTANCE_LOW);
        channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);

        Intent open = new Intent(this, SchulplanActivity.class);
        open.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent openAction = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE);
        Intent stop = new Intent(this, MonitoringService.class).setAction(STOP);
        PendingIntent stopAction = PendingIntent.getService(this, 0, stop, PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(title)
                .setContentText(message)
                .setVisibility(Notification.VISIBILITY_SECRET)
                .setContentIntent(openAction)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, stopLabel, stopAction).build())
                .build();
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTICE, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            } else {
                startForeground(NOTICE, notification);
            }
            state = 1;
        } catch (RuntimeException error) {
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onTimeout(int startId, int fgsType) {
        state = 0;
        stopSelf();
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        state = 0;
        stopSelf();
    }

    @Override
    public void onDestroy() {
        state = 0;
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
}
