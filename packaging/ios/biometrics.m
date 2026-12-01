#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdatomic.h>
#import <Foundation/Foundation.h>
#import <LocalAuthentication/LocalAuthentication.h>
#import <Security/Security.h>
#import <UserNotifications/UserNotifications.h>

static NSString *const NoticeIdentifier = @"schulplan-timetable";
static NSString *const AbsenceNoticeIdentifier = @"schulplan-absences";
static atomic_int notice_permission = -1;

@interface SchulplanNoticeDelegate : NSObject <UNUserNotificationCenterDelegate>
@end

@implementation SchulplanNoticeDelegate
- (void)userNotificationCenter:(UNUserNotificationCenter *)center
       willPresentNotification:(UNNotification *)notification
         withCompletionHandler:(void (^)(UNNotificationPresentationOptions))completion
{
    completion(UNNotificationPresentationOptionBanner | UNNotificationPresentationOptionList);
}
@end

static UNUserNotificationCenter *notice_center(void)
{
    static SchulplanNoticeDelegate *delegate;
    if (delegate == nil)
        delegate = [[SchulplanNoticeDelegate alloc] init];
    UNUserNotificationCenter *center = UNUserNotificationCenter.currentNotificationCenter;
    center.delegate = delegate;
    return center;
}

static PyObject *request_notices(PyObject *self, PyObject *unused)
{
    atomic_store(&notice_permission, -1);
    dispatch_async(dispatch_get_main_queue(), ^{
        [notice_center() requestAuthorizationWithOptions:UNAuthorizationOptionAlert completionHandler:^(BOOL granted, NSError *error) {
            atomic_store(&notice_permission, granted && error == nil ? 1 : 0);
        }];
    });
    Py_RETURN_NONE;
}

static PyObject *notice_status(PyObject *self, PyObject *unused)
{
    return PyLong_FromLong(atomic_load(&notice_permission));
}

static PyObject *show_notice(PyObject *self, PyObject *args)
{
    const char *title, *message, *kind = "timetable";
    if (!PyArg_ParseTuple(args, "ss|s", &title, &message, &kind))
        return NULL;
    @autoreleasepool {
        UNMutableNotificationContent *content = [[UNMutableNotificationContent alloc] init];
        content.title = [NSString stringWithUTF8String:title];
        content.body = [NSString stringWithUTF8String:message];
        NSString *identifier = [[NSString stringWithUTF8String:kind] isEqualToString:@"absences"]
            ? AbsenceNoticeIdentifier : NoticeIdentifier;
        UNNotificationRequest *request = [UNNotificationRequest requestWithIdentifier:identifier
                                                                               content:content trigger:nil];
        dispatch_async(dispatch_get_main_queue(), ^{
            [notice_center() addNotificationRequest:request withCompletionHandler:nil];
        });
    }
    Py_RETURN_TRUE;
}

static PyObject *dismiss_notices(PyObject *self, PyObject *unused)
{
    @autoreleasepool {
        dispatch_async(dispatch_get_main_queue(), ^{
            UNUserNotificationCenter *center = UNUserNotificationCenter.currentNotificationCenter;
            NSArray<NSString *> *identifiers = @[NoticeIdentifier, AbsenceNoticeIdentifier];
            [center removePendingNotificationRequestsWithIdentifiers:identifiers];
            [center removeDeliveredNotificationsWithIdentifiers:identifiers];
        });
    }
    Py_RETURN_NONE;
}

enum {
    Success = 1, Cancelled = 2, Unavailable = 3, Invalidated = 4, Failed = 5,
};

static const char ContextName[] = "schulplan.LAContext";

static NSDictionary *item(void)
{
    return @{
        (__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService: @"Schulplan.BiometricVault.v1",
        (__bridge id)kSecAttrAccount: @"VaultKey",
        (__bridge id)kSecAttrSynchronizable: @NO,
    };
}

static int status_for(OSStatus status)
{
    switch (status) {
        case errSecSuccess: return Success;
        case errSecUserCanceled: return Cancelled;
        case errSecItemNotFound: return Invalidated;
        case errSecAuthFailed:
        case errSecInteractionNotAllowed:
        case errSecNotAvailable: return Unavailable;
        default: return Failed;
    }
}

static PyObject *available(PyObject *self, PyObject *unused)
{
    @autoreleasepool {
        LAContext *context = [[LAContext alloc] init];
        BOOL ready = [context canEvaluatePolicy:LAPolicyDeviceOwnerAuthenticationWithBiometrics error:nil];
        return PyBool_FromLong(ready);
    }
}

static PyObject *method(PyObject *self, PyObject *unused)
{
    @autoreleasepool {
        LAContext *context = [[LAContext alloc] init];
        [context canEvaluatePolicy:LAPolicyDeviceOwnerAuthenticationWithBiometrics error:nil];
        switch (context.biometryType) {
            case LABiometryTypeFaceID: return PyUnicode_FromString("faceID");
            case LABiometryTypeTouchID: return PyUnicode_FromString("touchID");
            default: return PyUnicode_FromString("generic");
        }
    }
}

static PyObject *forget(PyObject *self, PyObject *unused)
{
    @autoreleasepool {
        OSStatus status = SecItemDelete((__bridge CFDictionaryRef)item());
        return PyBool_FromLong(status == errSecSuccess || status == errSecItemNotFound);
    }
}

static void destroy_context(PyObject *capsule)
{
    void *pointer = PyCapsule_GetPointer(capsule, ContextName);
    if (pointer != NULL) {
        CFRelease(pointer);
    }
}

static PyObject *make_context(PyObject *self, PyObject *args)
{
    const char *reason, *cancel;
    if (!PyArg_ParseTuple(args, "ss", &reason, &cancel))
        return NULL;
    @autoreleasepool {
        LAContext *context = [[LAContext alloc] init];
        context.localizedReason = [NSString stringWithUTF8String:reason];
        context.localizedCancelTitle = [NSString stringWithUTF8String:cancel];
        context.localizedFallbackTitle = @"";
        context.touchIDAuthenticationAllowableReuseDuration = 0;
        void *pointer = (__bridge_retained void *)context;
        PyObject *capsule = PyCapsule_New(pointer, ContextName, destroy_context);
        if (capsule == NULL)
            CFRelease(pointer);
        return capsule;
    }
}

static PyObject *cancel(PyObject *self, PyObject *capsule)
{
    void *pointer = PyCapsule_GetPointer(capsule, ContextName);
    if (pointer == NULL)
        return NULL;
    @autoreleasepool {
        [(__bridge LAContext *)pointer invalidate];
    }
    Py_RETURN_NONE;
}

static OSStatus enroll_item(const char *data, LAContext *context)
{
    SecAccessControlRef access = SecAccessControlCreateWithFlags(
        NULL, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, kSecAccessControlBiometryCurrentSet, NULL);
    if (access == NULL)
        return errSecNotAvailable;
    NSMutableDictionary *attributes = [item() mutableCopy];
    attributes[(__bridge id)kSecAttrAccessControl] = CFBridgingRelease(access);
    attributes[(__bridge id)kSecValueData] = [NSData dataWithBytes:data length:64];
    attributes[(__bridge id)kSecUseAuthenticationContext] = context;
    return SecItemAdd((__bridge CFDictionaryRef)attributes, NULL);
}

static int authorize_item(LAContext *context, int enroll, const char *data, NSData **output)
{
    NSError *error = nil;
    if (![context canEvaluatePolicy:LAPolicyDeviceOwnerAuthenticationWithBiometrics error:&error]) {
        if (error.code == LAErrorInvalidContext)
            return Cancelled;
        return !enroll && error.code == LAErrorBiometryNotEnrolled ? Invalidated : Unavailable;
    }

    if (enroll) {
        OSStatus status = enroll_item(data, context);
        if (status != errSecSuccess)
            return status_for(status);
    }

    NSMutableDictionary *query = [item() mutableCopy];
    query[(__bridge id)kSecUseAuthenticationContext] = context;
    query[(__bridge id)kSecReturnData] = @YES;
    query[(__bridge id)kSecMatchLimit] = (__bridge id)kSecMatchLimitOne;
    CFTypeRef found = NULL;
    OSStatus status = SecItemCopyMatching((__bridge CFDictionaryRef)query, &found);
    if (status != errSecSuccess)
        return status_for(status);

    NSData *envelope = CFBridgingRelease(found);
    if (envelope.length != 64)
        return Invalidated;
    *output = enroll ? [NSData data] : envelope;
    return Success;
}

static PyObject *authorize(PyObject *self, PyObject *args)
{
    PyObject *capsule;
    int enroll;
    const char *data;
    Py_ssize_t length;
    if (!PyArg_ParseTuple(args, "Opy#", &capsule, &enroll, &data, &length))
        return NULL;
    void *pointer = PyCapsule_GetPointer(capsule, ContextName);
    if (pointer == NULL)
        return NULL;

    @autoreleasepool {
        NSData *output = nil;
        int status = Invalidated;
        if (length == (enroll ? 64 : 0)) {
            Py_BEGIN_ALLOW_THREADS
            status = authorize_item((__bridge LAContext *)pointer, enroll, data, &output);
            Py_END_ALLOW_THREADS
        }
        return Py_BuildValue("(iy#)", status, output.length ? output.bytes : "", (Py_ssize_t)output.length);
    }
}

static PyMethodDef methods[] = {
    {"request_notices", request_notices, METH_NOARGS, NULL},
    {"notice_status", notice_status, METH_NOARGS, NULL},
    {"show_notice", show_notice, METH_VARARGS, NULL},
    {"dismiss_notices", dismiss_notices, METH_NOARGS, NULL},
    {"available", available, METH_NOARGS, NULL},
    {"method", method, METH_NOARGS, NULL},
    {"forget", forget, METH_NOARGS, NULL},
    {"context", make_context, METH_VARARGS, NULL},
    {"cancel", cancel, METH_O, NULL},
    {"authorize", authorize, METH_VARARGS, NULL},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT, "_schulplan_biometrics", NULL, 0, methods,
};

PyMODINIT_FUNC PyInit__schulplan_biometrics(void)
{
    return PyModule_Create(&module);
}
