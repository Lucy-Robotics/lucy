#include <errno.h>
#include <fcntl.h>
#include <jni.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

JNIEXPORT jint JNICALL
Java_com_lucyrobotics_lucy_ProgramLauncher_launch(JNIEnv *env, jobject self, jobjectArray command, jint shared_fd) {
    (void)self;
    enum { MAX_ARGUMENTS = 15 };
    const char *argv[MAX_ARGUMENTS + 1] = {0};
    jsize count = (*env)->GetArrayLength(env, command);
    pid_t pid = -1;
    if (count > 0 && count <= MAX_ARGUMENTS) {
        for (jsize i = 0; i < count; i++)
            argv[i] = (*env)->GetStringUTFChars(env, (*env)->GetObjectArrayElement(env, command, i), NULL);
        pid = fork();
        if (pid == 0) {
            fcntl(shared_fd, F_SETFD, 0);
            execv(argv[0], (char *const *)argv);
            _exit(127);
        }
    } else {
        errno = E2BIG;
    }
    if (pid < 0) {
        jclass failure = (*env)->FindClass(env, "java/io/IOException");
        (*env)->ThrowNew(env, failure, strerror(errno));
    }
    for (jsize i = 0; i < count && i < MAX_ARGUMENTS; i++)
        if (argv[i]) (*env)->ReleaseStringUTFChars(env, (*env)->GetObjectArrayElement(env, command, i), argv[i]);
    return pid;
}

JNIEXPORT void JNICALL
Java_com_lucyrobotics_lucy_ProgramLauncher_awaitExit(JNIEnv *env, jobject self, jint pid) {
    (void)env;
    (void)self;
    while (waitpid(pid, NULL, 0) < 0 && errno == EINTR) {
    }
}
