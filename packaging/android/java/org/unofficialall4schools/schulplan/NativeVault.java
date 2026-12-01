package org.unofficialall4schools.schulplan;

import android.app.Activity;
import android.content.pm.PackageManager;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.hardware.fingerprint.FingerprintManager;
import android.os.Build;
import android.os.CancellationSignal;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyInfo;
import android.security.keystore.KeyPermanentlyInvalidatedException;
import android.security.keystore.KeyProperties;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.AEADBadTagException;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;

public final class NativeVault {
    private static final String ALIAS = "schulplan.vault.biometric.v1";
    private static final int SUCCESS = 1;
    private static final int CANCELLED = 2;
    private static final int UNAVAILABLE = 3;
    private static final int INVALIDATED = 4;
    private static final int FAILED = 5;
    private static final int ENVELOPE_SIZE = 64;
    private static final int IV_SIZE = 12;
    private static final int PACKET_SIZE = IV_SIZE + ENVELOPE_SIZE + 16;
    private static volatile Activity activity;
    // The fields below are accessed only on the Android UI thread.
    private static CancellationSignal signal;
    private static int current;

    private NativeVault() {}

    public static void attach(Activity owner) {
        System.loadLibrary("schulplan_biometrics");
        activity = owner;
    }

    @SuppressWarnings("deprecation")
    private static boolean available() {
        Activity owner = activity;
        if (owner == null) {
            return false;
        }
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                BiometricManager manager = owner.getSystemService(BiometricManager.class);
                return manager != null && manager.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG)
                        == BiometricManager.BIOMETRIC_SUCCESS;
            }
            if (Build.VERSION.SDK_INT == 29) {
                BiometricManager manager = owner.getSystemService(BiometricManager.class);
                return manager != null && manager.canAuthenticate() == BiometricManager.BIOMETRIC_SUCCESS;
            }
            if (!owner.getPackageManager().hasSystemFeature(PackageManager.FEATURE_FINGERPRINT)) {
                return false;
            }
            FingerprintManager manager = owner.getSystemService(FingerprintManager.class);
            return manager != null && manager.hasEnrolledFingerprints();
        } catch (RuntimeException e) {
            return false;
        }
    }

    private static KeyStore keyStore() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        return store;
    }

    private static boolean forget() {
        try {
            keyStore().deleteEntry(ALIAS);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    @SuppressWarnings("deprecation")
    private static SecretKey generateKey() throws GeneralSecurityException {
        KeyGenParameterSpec.Builder spec = new KeyGenParameterSpec.Builder(
                ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setUserAuthenticationRequired(true)
                .setInvalidatedByBiometricEnrollment(true);
        if (Build.VERSION.SDK_INT >= 30) {
            spec.setUserAuthenticationParameters(0, KeyProperties.AUTH_BIOMETRIC_STRONG);
        } else {
            spec.setUserAuthenticationValidityDurationSeconds(-1);
        }
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(spec.build());
        SecretKey key = generator.generateKey();
        SecretKeyFactory factory = SecretKeyFactory.getInstance(key.getAlgorithm(), "AndroidKeyStore");
        KeyInfo info = (KeyInfo) factory.getKeySpec(key, KeyInfo.class);
        if (!info.isInsideSecureHardware() || !info.isUserAuthenticationRequirementEnforcedBySecureHardware()) {
            throw new GeneralSecurityException("Hardware-backed biometric authentication is unavailable");
        }
        return key;
    }

    private static native void complete(int request, int status, byte[] data);

    private static void finish(int request, int status, byte[] input, byte[] output) {
        if (current == request) {
            current = 0;
            signal = null;
            complete(request, status, output);
        }
        Arrays.fill(input, (byte) 0);
        if (output != null) {
            Arrays.fill(output, (byte) 0);
        }
    }

    private static void cancel(int request) {
        Activity owner = activity;
        if (owner != null) {
            owner.runOnUiThread(() -> {
                if (current == request && signal != null) {
                    signal.cancel();
                }
            });
        }
    }

    private static void begin(int request, boolean enroll, byte[] data, String title,
                              String reason, String cancelText) {
        Activity owner = activity;
        if (owner == null) {
            Arrays.fill(data, (byte) 0);
            complete(request, UNAVAILABLE, null);
            return;
        }
        owner.runOnUiThread(() -> authenticate(owner, request, enroll, data, title, reason, cancelText));
    }

    private static void authenticate(Activity owner, int request, boolean enroll, byte[] data,
                                     String title, String reason, String cancelText) {
        if (signal != null) {
            signal.cancel();
        }
        current = request;
        signal = new CancellationSignal();
        try {
            if (enroll ? data.length != ENVELOPE_SIZE : data.length != PACKET_SIZE) {
                finish(request, INVALIDATED, data, null);
                return;
            }
            SecretKey key = enroll ? generateKey() : (SecretKey) keyStore().getKey(ALIAS, null);
            if (key == null) {
                finish(request, INVALIDATED, data, null);
                return;
            }
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            if (enroll) {
                cipher.init(Cipher.ENCRYPT_MODE, key);
            } else {
                cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, data, 0, IV_SIZE));
            }
            BiometricPrompt.Builder builder = new BiometricPrompt.Builder(owner)
                    .setTitle(title)
                    .setSubtitle(reason)
                    .setNegativeButton(cancelText, owner.getMainExecutor(),
                            (dialog, button) -> finish(request, CANCELLED, data, null));
            if (Build.VERSION.SDK_INT >= 30) {
                builder.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG);
            }
            builder.build().authenticate(new BiometricPrompt.CryptoObject(cipher), signal,
                    owner.getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
                @Override
                public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult result) {
                    if (request != current) {
                        Arrays.fill(data, (byte) 0);
                        return;
                    }
                    try {
                        Cipher authorized = result.getCryptoObject().getCipher();
                        byte[] output;
                        if (enroll) {
                            byte[] iv = authorized.getIV();
                            if (iv.length != IV_SIZE) {
                                throw new GeneralSecurityException("Unexpected AES-GCM IV size");
                            }
                            output = Arrays.copyOf(iv, PACKET_SIZE);
                            authorized.doFinal(data, 0, data.length, output, IV_SIZE);
                        } else {
                            output = authorized.doFinal(data, IV_SIZE, data.length - IV_SIZE);
                        }
                        finish(request, SUCCESS, data, output);
                    } catch (AEADBadTagException e) {
                        finish(request, INVALIDATED, data, null);
                    } catch (GeneralSecurityException | RuntimeException e) {
                        finish(request, FAILED, data, null);
                    }
                }

                @Override
                public void onAuthenticationError(int code, CharSequence message) {
                    int status;
                    switch (code) {
                        case BiometricPrompt.BIOMETRIC_ERROR_CANCELED:
                        case BiometricPrompt.BIOMETRIC_ERROR_USER_CANCELED:
                            status = CANCELLED;
                            break;
                        case BiometricPrompt.BIOMETRIC_ERROR_NO_BIOMETRICS:
                            status = enroll ? UNAVAILABLE : INVALIDATED;
                            break;
                        default:
                            status = UNAVAILABLE;
                    }
                    finish(request, status, data, null);
                }
            });
        } catch (KeyPermanentlyInvalidatedException e) {
            finish(request, INVALIDATED, data, null);
        } catch (Exception e) {
            finish(request, enroll ? UNAVAILABLE : FAILED, data, null);
        }
    }
}
