// The program the browser starts. It has its own name so macOS can ask, once, whether "Reels to Obsidian"
// may use the Desktop folder. A shell script or Python can't ask on its own behalf.
//   (no argument)  talk to the extension
//   detach         start a run that outlives the browser, then exit
//   run            do that run
import Foundation

let me = URL(fileURLWithPath: Bundle.main.executablePath!).resolvingSymlinksInPath()
struct Config: Decodable { let path, python, project: String }
let config = try! JSONDecoder().decode(Config.self, from: Data(contentsOf: me.deletingLastPathComponent().appendingPathComponent("config.json")))
setenv("PATH", config.path, 1)
setenv("PYTHONDONTWRITEBYTECODE", "1", 1)
setenv("REELS_LAUNCHER", me.path, 1)

func spawn(_ args: [String], detached: Bool = false) -> pid_t {
    var attr: posix_spawnattr_t?
    posix_spawnattr_init(&attr)
    if detached {
        posix_spawnattr_setflags(&attr, Int16(POSIX_SPAWN_SETSID))
        // Without this, macOS ties the run's folder access to the browser's helper, which exits before it.
        typealias Disclaim = @convention(c) (UnsafeMutablePointer<posix_spawnattr_t?>, Int32) -> Int32
        if let f = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "responsibility_spawnattrs_setdisclaim") {
            _ = unsafeBitCast(f, to: Disclaim.self)(&attr, 1)
        }
    }
    var argv = args.map { strdup($0) } + [nil]
    var pid: pid_t = 0
    let err = posix_spawn(&pid, args[0], nil, &attr, &argv, environ)
    if err != 0 { fputs("Could not start \(args[0]): \(String(cString: strerror(err)))\n", stderr); exit(1) }
    return pid
}

func wait(_ pid: pid_t) -> Never {
    var status: Int32 = 0
    while waitpid(pid, &status, 0) == -1 && errno == EINTR {}
    exit(status & 0x7f == 0 ? (status >> 8) & 0xff : 1)
}

switch CommandLine.arguments.dropFirst().first {
case "detach": _ = spawn([me.path, "run"], detached: true)
case "run": wait(spawn(["/usr/bin/caffeinate", "-i", config.python, "-u", config.project + "/reels"]))
default: wait(spawn([config.python, config.project + "/tools/host.py"]))
}
