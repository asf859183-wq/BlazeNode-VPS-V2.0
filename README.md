# BlazeNodes VPS panel
    chmod +x freenode && ./freenode setup && ./freenode      # real VMs (./freenode demo = fake VMs)
Open http://HOST:8000/admin.html, create the admin, then Settings (company name, logo, specs; default 2 vCPU / 2 GB / 10 GB).
Admin > Nodes > Add node > Download zip (KVM or LXC), unzip on any VPS, run ./setup.sh then ./start.sh.
The node opens a trycloudflare.com tunnel and registers it with the panel (set a public Panel URL in Settings).
Users: dashboard.html. Terminal: terminal.html asks for server ID (BN-XXXXXX) and password.
