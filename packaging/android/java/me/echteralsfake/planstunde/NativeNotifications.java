package me.echteralsfake.planstunde;

import android.Manifest;
import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

final class NativeNotifications {
    static final int REQUEST = 1764;
    private static final String CHANNEL = "timetable";
    private static final int NOTICE = 1;
    private static final String ABSENCE_CHANNEL = "absences";
    private static final int ABSENCE_NOTICE = 3;
    private static volatile Activity activity;
    private static volatile boolean requesting;

    static void attach(Activity owner) {
        activity = owner;
    }

    static void permissionResult() {
        requesting = false;
    }

    private static NotificationManager manager() {
        return activity == null ? null : activity.getSystemService(NotificationManager.class);
    }

    private static int status() {
        if (requesting) {
            return -1;
        }
        NotificationManager manager = manager();
        return manager != null && manager.areNotificationsEnabled() ? 1 : 0;
    }

    private static boolean request() {
        Activity owner = activity;
        if (owner == null) {
            return false;
        }
        if (Build.VERSION.SDK_INT >= 33 && !requesting
                && owner.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requesting = true;
            owner.runOnUiThread(() -> {
                try {
                    owner.requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQUEST);
                } catch (RuntimeException error) {
                    requesting = false;
                }
            });
        }
        return true;
    }

    private static boolean show(String title, String body, String label) {
        return show(title, body, label, CHANNEL, NOTICE);
    }

    private static boolean showAbsence(String title, String body, String label) {
        return show(title, body, label, ABSENCE_CHANNEL, ABSENCE_NOTICE);
    }

    private static boolean show(String title, String body, String label, String channelId, int noticeId) {
        Activity owner = activity;
        NotificationManager manager = manager();
        if (owner == null || manager == null || status() != 1) {
            return false;
        }
        NotificationChannel channel = new NotificationChannel(channelId, label, NotificationManager.IMPORTANCE_DEFAULT);
        channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        if (manager.getNotificationChannel(channelId).getImportance() == NotificationManager.IMPORTANCE_NONE) {
            return false;
        }
        Intent open = new Intent(owner, PlanstundeActivity.class);
        open.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent action = PendingIntent.getActivity(owner, 0, open, PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(owner, channelId)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(title)
                .setContentText(body)
                .setVisibility(Notification.VISIBILITY_SECRET)
                .setContentIntent(action)
                .setAutoCancel(true)
                .build();
        manager.notify(noticeId, notification);
        return true;
    }

    private static void dismiss() {
        NotificationManager manager = manager();
        if (manager != null) {
            manager.cancel(NOTICE);
            manager.cancel(ABSENCE_NOTICE);
        }
    }

    private static boolean startMonitor(String title, String body, String stopLabel) {
        Activity owner = activity;
        return owner != null && status() == 1 && MonitoringService.start(owner, title, body, stopLabel);
    }

    private static int monitorStatus() {
        return MonitoringService.canShowIndicator(manager()) ? MonitoringService.status() : 0;
    }

    private static void stopMonitor() {
        Activity owner = activity;
        if (owner != null && MonitoringService.status() != 0) {
            MonitoringService.stop(owner);
        }
    }

    private static boolean hideForMonitor() {
        Activity owner = activity;
        if (owner == null || MonitoringService.status() != 1) {
            return false;
        }
        owner.runOnUiThread(() -> owner.moveTaskToBack(true));
        return true;
    }
}
