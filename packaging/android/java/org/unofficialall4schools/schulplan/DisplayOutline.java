package org.unofficialall4schools.schulplan;

import android.app.Activity;
import android.os.Build;
import android.util.AtomicFile;
import android.util.Log;
import android.view.RoundedCorner;
import android.view.View;
import android.view.WindowInsets;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONObject;

/** Publishes window-relative rounded corners for the Qt edge overlay. */
final class DisplayOutline {
    private final Activity activity;
    private final AtomicFile destination;
    private String previous = "";

    DisplayOutline(Activity activity) {
        this.activity = activity;
        destination = new AtomicFile(new File(activity.getFilesDir(), "display-outline.json"));
    }

    void watch() {
        View decor = activity.getWindow().getDecorView();
        decor.getViewTreeObserver().addOnGlobalLayoutListener(this::publish);
        decor.post(this::publish);
    }

    private void publish() {
        View content = activity.findViewById(android.R.id.content);
        if (content == null || content.getWidth() == 0 || content.getHeight() == 0) {
            return;
        }

        FileOutputStream stream = null;
        try {
            int[] offset = new int[2];
            content.getLocationInWindow(offset);
            WindowInsets insets = activity.getWindow().getDecorView().getRootWindowInsets();
            JSONArray corners = new JSONArray();
            for (int position = 0; position < 4; position++) {
                int x = position == 1 || position == 2 ? content.getWidth() : 0;
                int y = position >= 2 ? content.getHeight() : 0;
                int radius = 0;
                if (Build.VERSION.SDK_INT >= 31 && insets != null) {
                    RoundedCorner corner = insets.getRoundedCorner(position);
                    if (corner != null) {
                        radius = corner.getRadius();
                        x = corner.getCenter().x - offset[0];
                        y = corner.getCenter().y - offset[1];
                    }
                }
                corners.put(new JSONObject().put("x", x).put("y", y).put("radius", radius));
            }
            String geometry = new JSONObject().put("width", content.getWidth())
                    .put("height", content.getHeight()).put("corners", corners).toString();
            if (previous.equals(geometry)) {
                return;
            }
            stream = destination.startWrite();
            stream.write(geometry.getBytes(StandardCharsets.UTF_8));
            destination.finishWrite(stream);
            previous = geometry;
        } catch (Exception failure) {
            if (stream != null) {
                destination.failWrite(stream);
            }
            Log.w("Schulplan", "Could not publish display geometry");
        }
    }
}
