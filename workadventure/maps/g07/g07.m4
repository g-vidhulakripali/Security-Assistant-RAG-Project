include(`script_snippets/api/init.m4')dnl
include(`script_snippets/api/nav.m4')dnl
include(`script_snippets/api/room.m4')dnl
include(`script_snippets/api/ui.m4')dnl
include(`script_snippets/composite/forloop2.m4')dnl
const campus = "";

INIT(`setup();')

function setup() {
    const local = !campus && WA.room.mapURL === "http://maps.workadventure.localhost/g07/map.tmj";
    const viewerURL = "http://127.0.0.1:6087/vnc.html?autoconnect=1&resize=scale&reconnect=1";
    let current;
    const close = panel => panel.close().catch(() => {});

    function leave() {
        if (!current) return;
        current.abort.abort();
        current.action?.remove();
        current.panels.forEach(close);
        current = undefined;
    }

    function enter(number) {
        leave();
        const seat = current = {number, panels: [], abort: new AbortController()};
        const prompt = message => {
            seat.action = USER_CONFIRMATION(`message', `connect')
        };
        async function connect() {
            if (current !== seat || seat.busy || (!local && seat.panels.length)) return;
            seat.action?.remove();
            seat.action = undefined;
            const guest = WA.player.tags.includes("hacking-guest");
            if (!local && (!campus || (!guest && !WA.player.tags.includes("hacking")))) {
                WA.chat.sendChatMessage(!campus
                    ? "This G07 room is in preview mode. Campus access is not configured."
                    : "This workstation requires a course or guest account.", "G07");
                return;
            }
            seat.busy = true;
            try {
                if (local) {
                    await Promise.all(seat.panels.splice(0).map(close));
                    if (current !== seat) return;
                    const panel = OPEN_COWEBSITE(`viewerURL', `false', `"fullscreen"', `80')
                    if (current !== seat) return close(panel);
                    seat.panels.push(panel);
                    prompt("Press SPACE to reopen Kali");
                    return;
                }
                const origin = new URL(campus);
                const token = WA.player.userRoomToken;
                const machine = guest ? "kali-test-" + (number + 9) : WA.player.id;
                if (origin.protocol !== "https:" || !token || machine == null) throw Error();
                const auth = new URL("/extensions/getNoVNCPassword/", origin);
                auth.searchParams.set("token", token);
                const reply = await fetch(auth, {
                    cache: "no-store", redirect: "error", signal: seat.abort.signal,
                    referrerPolicy: "no-referrer"
                });
                if (!reply.ok) throw Error();
                const password = (await reply.text()).trim();
                if (!password) throw Error();
                const viewer = new URL("/websockify/index.html", origin);
                viewer.search = new URLSearchParams({path: machine, password, service: "noVNC", token});
                const score = new URL("/ctf/", origin);
                score.searchParams.set("token", token);
                for (const url of guest ? [viewer] : [score, viewer]) {
                    if (current !== seat) return;
                    const panel = OPEN_COWEBSITE(`url.href', `false', `"fullscreen"')
                    if (current !== seat) return close(panel);
                    seat.panels.push(panel);
                }
            } catch {
                if (current !== seat) return;
                seat.panels.splice(0).forEach(close);
                prompt("Workstation unavailable. Press SPACE to retry.");
            } finally {
                seat.busy = false;
            }
        }
        prompt("G07 desk " + number + " · Press SPACE for " + (local ? "Kali" : campus ? "your workstation" : "room information"));
    }

forloop(`i', `1', `21', `    ENTER_LAYER(`user-i', `enter(i);')
    LEAVE_LAYER(`user-i', `if (current?.number === i) leave();')
')
}
