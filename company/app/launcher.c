/* Swift & Steady: the app's tiny starter (lives in the .app bundle).
   It runs the bot folder's own Python *inside this app's process*, so the Dock shows
   "Swift & Steady" with the logo (not "Python"), and the code always comes straight from the
   bot folder: any change there shows up the next time the app opens. */
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

typedef int (*py_main_t)(int, char **);

static void alert(const char *msg) {
    char cmd[1024];
    snprintf(cmd, sizeof cmd, "/usr/bin/osascript -e 'display alert \"Swift & Steady couldn\\'t start\" message \"%s\"'", msg);
    system(cmd);
}

int main(void) {
    if (chdir(BOT) != 0) { alert("The bot folder is missing: " BOT); return 1; }
    void *lib = dlopen(PYLIB, RTLD_NOW | RTLD_GLOBAL);
    if (!lib) { alert("Python wasn't found. In Terminal, in the bot folder, run: uv sync"); return 1; }
    py_main_t py_main = (py_main_t)dlsym(lib, "Py_BytesMain");
    if (!py_main) { alert("This Python can't be started."); return 1; }
    setenv("PYTHONNOUSERSITE", "1", 1);
    setenv("PATH", HOMEDIR "/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", 1);
    char *args[] = {BOT "/.venv/bin/python", "-m", "trading_bot.app.main", NULL};
    return py_main(3, args);
}
