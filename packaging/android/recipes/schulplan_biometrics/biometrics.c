#include <jni.h>
#include <pthread.h>
#include <string.h>

static JavaVM *vm;
static jclass vault;
static jclass notifications;
static pthread_mutex_t result_lock = PTHREAD_MUTEX_INITIALIZER;
static int next_id;
static int request;
static int result;
static unsigned char payload[128];
static int payload_size;

static void clear_payload(void)
{
    volatile unsigned char *cursor = payload;
    for (size_t index = 0; index < sizeof(payload); ++index)
        cursor[index] = 0;
    payload_size = 0;
}

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *instance, void *reserved)
{
    JNIEnv *env;
    if ((*instance)->GetEnv(instance, (void **)&env, JNI_VERSION_1_6) != JNI_OK)
        return JNI_ERR;
    jclass local = (*env)->FindClass(env, "me/echteralsfake/planstunde/NativeVault");
    if (local == NULL)
        return JNI_ERR;
    vault = (*env)->NewGlobalRef(env, local);
    jclass notices = (*env)->FindClass(env, "me/echteralsfake/planstunde/NativeNotifications");
    if (notices == NULL)
        return JNI_ERR;
    notifications = (*env)->NewGlobalRef(env, notices);
    vm = instance;
    return vault != NULL && notifications != NULL ? JNI_VERSION_1_6 : JNI_ERR;
}

static JNIEnv *environment(int *attached)
{
    JNIEnv *env = NULL;
    if (vm == NULL)
        return NULL;
    *attached = (*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) == JNI_EDETACHED;
    if (*attached && (*vm)->AttachCurrentThread(vm, &env, NULL) != JNI_OK)
        return NULL;
    return env;
}

static int close_environment(JNIEnv *env, int attached)
{
    int ok = !(*env)->ExceptionCheck(env);
    if (!ok)
        (*env)->ExceptionClear(env);
    if (attached)
        (*vm)->DetachCurrentThread(vm);
    return ok;
}

static int boolean_method(jclass owner, const char *method)
{
    int attached;
    JNIEnv *env = environment(&attached);
    if (env == NULL)
        return 0;
    jmethodID id = (*env)->GetStaticMethodID(env, owner, method, "()Z");
    int value = id != NULL && (*env)->CallStaticBooleanMethod(env, owner, id);
    return close_environment(env, attached) && value;
}

int vault_available(void)
{
    return boolean_method(vault, "available");
}

int vault_forget(void)
{
    return boolean_method(vault, "forget");
}

int notices_request(void)
{
    return boolean_method(notifications, "request");
}

static int notice_int(const char *name)
{
    int attached;
    JNIEnv *env = environment(&attached);
    if (env == NULL)
        return 0;
    jmethodID method = (*env)->GetStaticMethodID(env, notifications, name, "()I");
    int status = method != NULL ? (*env)->CallStaticIntMethod(env, notifications, method) : 0;
    return close_environment(env, attached) ? status : 0;
}

static int notice_text(const char *name, const char *title, const char *body, const char *label)
{
    int attached;
    JNIEnv *env = environment(&attached);
    if (env == NULL)
        return 0;
    if ((*env)->PushLocalFrame(env, 3) < 0) {
        close_environment(env, attached);
        return 0;
    }
    jmethodID method = (*env)->GetStaticMethodID(env, notifications, name,
            "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)Z");
    jstring java_title = method ? (*env)->NewStringUTF(env, title) : NULL;
    jstring java_body = java_title ? (*env)->NewStringUTF(env, body) : NULL;
    jstring java_label = java_body ? (*env)->NewStringUTF(env, label) : NULL;
    int shown = java_label && (*env)->CallStaticBooleanMethod(env, notifications, method,
                                                               java_title, java_body, java_label);
    (*env)->PopLocalFrame(env, NULL);
    return close_environment(env, attached) && shown;
}

static void notice_action(const char *name)
{
    int attached;
    JNIEnv *env = environment(&attached);
    if (env == NULL)
        return;
    jmethodID method = (*env)->GetStaticMethodID(env, notifications, name, "()V");
    if (method != NULL)
        (*env)->CallStaticVoidMethod(env, notifications, method);
    close_environment(env, attached);
}

int notices_status(void)
{
    return notice_int("status");
}

int notices_show(const char *title, const char *body, const char *label)
{
    return notice_text("show", title, body, label);
}

int absence_notices_show(const char *title, const char *body, const char *label)
{
    return notice_text("showAbsence", title, body, label);
}

void notices_dismiss(void)
{
    notice_action("dismiss");
}

int monitor_start(const char *title, const char *message, const char *stop_label)
{
    return notice_text("startMonitor", title, message, stop_label);
}

int monitor_status(void)
{
    return notice_int("monitorStatus");
}

void monitor_stop(void)
{
    notice_action("stopMonitor");
}

int monitor_hide(void)
{
    return boolean_method(notifications, "hideForMonitor");
}

int vault_begin(int enroll, const char *data, int size, const char *title,
                const char *reason, const char *cancel)
{
    int attached;
    JNIEnv *env = environment(&attached);
    if (env == NULL)
        return 0;

    if ((*env)->PushLocalFrame(env, 4) < 0) {
        close_environment(env, attached);
        return 0;
    }

    pthread_mutex_lock(&result_lock);
    if (next_id == 2147483647)
        next_id = 0;
    int id = ++next_id;
    request = id;
    result = 0;
    clear_payload();
    pthread_mutex_unlock(&result_lock);

    jmethodID method = (*env)->GetStaticMethodID(env, vault, "begin",
            "(IZ[BLjava/lang/String;Ljava/lang/String;Ljava/lang/String;)V");
    jbyteArray input = method ? (*env)->NewByteArray(env, size) : NULL;
    jstring java_title = input ? (*env)->NewStringUTF(env, title) : NULL;
    jstring java_reason = java_title ? (*env)->NewStringUTF(env, reason) : NULL;
    jstring java_cancel = java_reason ? (*env)->NewStringUTF(env, cancel) : NULL;
    int ready = java_cancel != NULL;
    if (ready) {
        (*env)->SetByteArrayRegion(env, input, 0, size, (const jbyte *)data);
        (*env)->CallStaticVoidMethod(env, vault, method, id, (jboolean)enroll, input,
                                     java_title, java_reason, java_cancel);
    }
    (*env)->PopLocalFrame(env, NULL);
    return close_environment(env, attached) && ready ? id : 0;
}

JNIEXPORT void JNICALL Java_me_echteralsfake_planstunde_NativeVault_complete(
    JNIEnv *env, jclass owner, jint id, jint status, jbyteArray data)
{
    pthread_mutex_lock(&result_lock);
    if (request == id && result == 0) {
        result = status;
        if (data != NULL) {
            jsize size = (*env)->GetArrayLength(env, data);
            if (size <= (jsize)sizeof(payload)) {
                (*env)->GetByteArrayRegion(env, data, 0, size, (jbyte *)payload);
                payload_size = size;
            } else {
                result = 5;
            }
        }
    }
    pthread_mutex_unlock(&result_lock);
}

int vault_poll(int id, unsigned char *out, int *size)
{
    pthread_mutex_lock(&result_lock);
    int status = request == id ? result : 2;
    *size = 0;
    if (status == 1 && payload_size > 0) {
        memcpy(out, payload, payload_size);
        *size = payload_size;
        clear_payload();
    }
    pthread_mutex_unlock(&result_lock);
    return status;
}

void vault_cancel(int id)
{
    pthread_mutex_lock(&result_lock);
    int pending = request == id && result == 0;
    if (request == id) {
        request = 0;
        clear_payload();
    }
    pthread_mutex_unlock(&result_lock);
    if (!pending)
        return;
    int attached;
    JNIEnv *env = environment(&attached);
    if (env == NULL)
        return;
    jmethodID method = (*env)->GetStaticMethodID(env, vault, "cancel", "(I)V");
    if (method != NULL)
        (*env)->CallStaticVoidMethod(env, vault, method, id);
    close_environment(env, attached);
}
