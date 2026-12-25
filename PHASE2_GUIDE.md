# PanicLink Phase 2: how it works and how to set it up

The code has no comments, so this file explains it. PHASE2_EVIDENCE.md has the commands and screenshots for the report.

## 1. The two settings you may want to change

Open `deploy/settings.sh`. The first two lines are the only ones to edit:

```
ROLL=bscs00081
LAB_CARD=enp0s8
```

- `ROLL` gives the VM names (`bscs00081-web`, `bscs00081-api`) and, from its last two digits, the network `192.168.81.0/24`.
  The brief asks for Partner A's roll number here. `bscs00081` is a placeholder, so change it before you take screenshots
  that will be graded. The addresses in this guide change with it.
- `LAB_CARD` is the name of the host-only network card inside the VMs. `ip -br addr` shows it. In VirtualBox it is usually `enp0s8`.

## 2. How the parts fit together

```
Browser on your laptop            VM1  bscs00081-web                VM2  bscs00081-api
192.168.81.1        --HTTP:80-->  Nginx 192.168.81.10  --:8000-->   gunicorn + FastAPI 192.168.81.20
                                  /          Vue build              PostgreSQL 127.0.0.1:5432
                                  /api/...   sent to VM2            socket hub 0.0.0.0:9000
```

The website always calls addresses that start with `/api/v1`. On your laptop Vite passes them to the backend, on VM1 Nginx does.
So the same website code works in both places, and the browser never talks to VM2.

### The website, `frontend/src`

| File | What it does |
|---|---|
| `api.js` | The one function that calls the backend with `fetch`. Turns every failure into a message a person can read. |
| `store.js` | Keeps the logged-in user, the groups and the alerts. Asks for `/alerts/pending` and `/alerts` about once a second, and for the groups every 5 seconds. |
| `clock.js` | Ticks once a second in a web worker. Browsers slow down normal timers in a tab that is not in front, but not this one. |
| `sound.js` | Plays an alarm once for each new alert. |
| `location.js` | Reads the browser's GPS. While your alert is active it sends your position every 5 seconds. |
| `time.js` | Shows a date as a short local time. |
| `router.js` | The page addresses. Sends logged-out visitors to the login page. |
| `App.vue` | The header, the red strip that appears when someone needs help, and the "can't reach the server" notice. |
| `pages/Register.vue`, `Login.vue` | Create an account, log in. |
| `pages/Home.vue` | The SOS button and the form: group, message, and where you are. |
| `pages/Alerts.vue` | The list of stored records: active alerts first, then past ones. |
| `pages/Groups.vue`, `Group.vue` | Make a group. Members with online dots. Admins add, remove, rename, promote and demote. |
| `pages/Person.vue` | The groups you share with someone. |
| `pages/Account.vue` | Your details, change password, log out. |
| `components/AlertCard.vue` | One alert, with the map link and the Resolve button. |
| `components/SureButton.vue` | A button that asks once more before it removes someone or leaves a group. |
| `colors.css`, `style.css`, `assets/` | The logo colors, the styles, and the logo files. Swap these to change the look. |

### What happens when Sara presses SOS

1. The page waits up to 4 seconds for a GPS position. If there is none, it sends the alert without it, so the alert is never blocked.
2. The backend encrypts the location, saves the alert, and asks the hub to push it to members using `client.py`.
3. Members with the website open get it at the next check, about a second later. An alarm sounds, the tab title says who needs help, and a red strip
   shows on whatever page they are on.
4. Members who are logged out get it at their next login, marked "missed while away".
5. When anyone in the group presses Resolve, or Sara presses "I'm safe", the alert turns green for everyone.

### Things to know

- **GPS does not work on the VM yet.** Browsers only share location on `localhost` or HTTPS. On `http://192.168.81.10` the page
  asks people to type where they are. GPS starts working there when you add HTTPS in Phase 3.
- **A login token lasts 20 minutes**, because the brief asks for 15 to 30. While the website is open it gets a new token every
  10 minutes, so an SOS or a waiting guardian is never cut off. Close the website for more than 20 minutes and you have to log in
  again. Alerts sent in between are kept and shown then.
- **Changing your password logs out your other devices.** Tokens made before the change stop working.
- **Keep the page open.** A phone that locks its screen or closes the browser stops the page, so alerts show when it opens again.
- **The alarm needs one click first.** Browsers block sound on a page until the person clicks or types on it. Logging in counts.
- **The page cannot read the login token.** It is in an HttpOnly cookie, so the page asks `/auth/me` who is logged in.

### The backend changes

- `security.client_ip()` finds the real sender. It trusts `X-Real-IP` only when the request comes from VM1 (`PROXY_IP` in `.env`),
  so nobody can fake it by calling VM2 directly.
- `/whoami` still returns `client_ip` as the backend's own TCP connection sees it, and now also `x_real_ip`,
  `x_forwarded_for` and `real_client_ip`.
- `log_client` in `main.py` writes one line for each request with both addresses. Q4 in the brief needs that line.
- `upgrade.py` creates the tables, and changes Phase 1 tables to the new layout.
- Changing roles locks the group row first, so two admins who demote each other at the same moment can't leave a group with no admin.

### Why gunicorn listens on two addresses

`192.168.81.20:8000` is for Nginx, as the brief asks. `127.0.0.1:8000` is for the socket hub on the same VM: the `/internal` and
`/admin` routes accept only the server itself, from 127.0.0.1. `ss -tulnp` therefore shows two lines for port 8000.

## 3. Run it on your laptop first

You need Python 3.12, PostgreSQL 16, and Node.js 22.12 or newer. The backend setup (packages, database, `.env`) is in README.md, section 2.

You can keep your Phase 1 database. The backend changes the old tables to the new layout the first time it starts and keeps your
data. `python reset_db.py --yes` in `backend` is only for when you want an empty database. It deletes everything.

Then use four terminals, each starting in the project folder with the venv active:

```
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
python sockets/server.py
cd frontend && npm install && npm run dev
python tests/smoke_test.py
```

In Windows PowerShell 5, type the parts around `&&` as separate commands.

Open http://localhost:5173. Use one normal and one private window to be two people at once.

When it works, make the files for VM1. This creates `frontend/dist`:

```
cd frontend
npm run build
```

## 4. Make the two VMs

1. In VirtualBox, open the host network manager. Make a host-only network with the address `192.168.81.1`, mask `255.255.255.0`,
   and the DHCP server **off**.
2. Make two VMs with **Ubuntu Server 24.04** (2 GB memory, 20 GB disk). It brings Python 3.12 and PostgreSQL 16, which the brief
   asks for. Ubuntu 22.04 has older versions of both.
3. Give each VM two network cards: Adapter 1 = NAT, Adapter 2 = Host-only.
4. In the installer, make a user called `student` and tick **Install OpenSSH server**.

Now give each VM a temporary address, so that your laptop can copy files to it. Type this in the VM window.

VM1:
```
sudo ip addr add 192.168.81.10/24 dev enp0s8
sudo ip link set enp0s8 up
```
VM2:
```
sudo ip addr add 192.168.81.20/24 dev enp0s8
sudo ip link set enp0s8 up
```

## 5. Set up VM2 (backend and database)

On your laptop, in the project folder:

```
ssh student@192.168.81.20 "mkdir -p paniclink"
scp -r backend sockets tests deploy requirements.txt student@192.168.81.20:paniclink/
ssh student@192.168.81.20
```

On VM2:

```
cd paniclink/deploy
bash network.sh vm2
bash vm2/setup.sh
```

`network.sh` writes the static address into netplan, so it stays after a reboot. `setup.sh` does the rest:

1. sets the hostname, and tells cloud-init not to change it back at the next boot
2. installs PostgreSQL and Python's venv
3. copies the app to `/opt/paniclink`
4. makes a new `.env` with new random secrets, which only the `paniclink` user can read
5. makes PostgreSQL listen on `localhost` only, and lets the `paniclink` database user in only from `127.0.0.1/32`
   with `scram-sha-256`
6. starts the backend and the hub as services that also start after a reboot

Don't copy your laptop's `.env` to VM2. If you run `setup.sh` again it keeps the `.env` that is there.

## 6. Set up VM1 (Nginx and the website)

On your laptop:

```
ssh student@192.168.81.10 "mkdir -p paniclink"
scp -r deploy student@192.168.81.10:paniclink/
ssh student@192.168.81.10
```

On VM1:

```
cd paniclink/deploy
bash network.sh vm1
bash vm1/setup.sh
exit
```

Back on your laptop, copy the website:

```
scp -r frontend/dist/. student@192.168.81.10:/var/www/app/
```

Open **http://192.168.81.10**. Then run the check from your laptop:

```
python tests/web_test.py http://192.168.81.10
```

## 7. When something changes

| You changed | Do this |
|---|---|
| the website | `npm run build`, then the last `scp` command again |
| the backend or hub | copy the files to VM2 again and run `bash vm2/setup.sh` |
| `deploy/settings.sh` | copy `deploy` to both VMs, then run `network.sh` and `setup.sh` on both |

## 8. When something doesn't work

| What you see | Look at |
|---|---|
| The page doesn't open | On VM1: `sudo nginx -t` and `systemctl status nginx`. From your laptop: `ping 192.168.81.10` |
| "The server is not answering right now" | On VM1: `curl http://api.lab.local:8000/api/v1/health`. On VM2: `systemctl status paniclink-api` |
| `setup.sh` waits at "Waiting for cache lock" | A new Ubuntu is installing its own updates. Leave it, the script goes on by itself when Ubuntu is done |
| Backend errors | On VM2: `sudo journalctl -u paniclink-api -n 50` |
| Hub errors | On VM2: `sudo journalctl -u paniclink-hub -n 50` |
| 403 Forbidden or 404 from Nginx on `/` | `ls /var/www/app` on VM1 must show `index.html` |
