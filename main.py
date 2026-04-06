import tkinter as tk
from tkinter import ttk
from tkinter import font
import subprocess
from threading import Thread, Event
import ntcore
from time import time, sleep

stop_event = Event()  # replaces do_end

class NTAdapter:
    
    previous_timestamp = -1
    is_active = False
    time_of_last_timestamp_update = 0
    TIME_TILL_INACTIVE = 0.25

    TIME_TILL_GIVE_UP = 10

    connected = False


    def __init__(self):
        pass

    def connect(self):
        self.inst = ntcore.NetworkTableInstance.getDefault()
        self.table = self.inst.getTable("AdvantageKit")
        self.timestamp = self.table.getDoubleTopic("RealOutputs/QuestNav/LastUpdateTimestamp").subscribe(-1)
        self.battery = self.table.getIntegerTopic("RealOutputs/QuestNav/Battery").subscribe(0)
        self.inst.startClient4("QuestADB")
        self.inst.setServerTeam(10589)
        #self.inst.startDSClient()

        started_waiting = time()
        while time() - started_waiting < 1 and not self.connected:
            self.try_reconnect()

    def try_reconnect(self):
        self.connected = self.inst.isConnected()
        if not self.connected:
            print("not connected")
            connection_nt_label.configure(text="Not connected to NT", bg="red")
        else:
            print("connected.")
            print(self.inst.getConnections())
            connection_nt_label.configure(text="Connected to NT", bg="green")
            adb_adapter.connect_adb()

            started_waiting = time()
            while (val := self.timestamp.get()) == -1:
                print("waiting for data sync...")
                sleep(.05)
                if time() - started_waiting > 1:
                    print("timeout")
                    break

            self.previous_timestamp = val
            print("data ready:", self.previous_timestamp)

    def update(self):
        if self.previous_timestamp == -1:
            self.is_active = False
        elif self.previous_timestamp != self.timestamp.get():
            self.time_of_last_timestamp_update = time()
            self.is_active = True
            self.previous_timestamp = self.timestamp.get()
        else:
            if time() - self.time_of_last_timestamp_update > self.TIME_TILL_INACTIVE:
                self.is_active = False
            else:
                pass # Not enough time has passed to consider it inactive...
                #print("Down for " + str(time() - self.time_of_last_timestamp_update) + " sec")

    def close(self):
        self.inst.stopClient()


class ADBAdapter(Thread):
    base_ip = "10.105.89."
    base_command = "adb.exe"
    port = "5555"
    is_connected = False

    reconnect_start_time = time()

    def __init__(self):
        super().__init__(daemon=True)  # daemon=True: thread won't block process exit

    def run(self):
        while not stop_event.wait(timeout=0.05):  # wakes instantly on set(), else polls every 50ms
            nt_adapter.update()
            if nt_adapter.is_active:
                connection_quest_nt_indicator.configure(text=f"Connected (Timestamp of {int(nt_adapter.previous_timestamp)})", bg="green")
                battery_nt_label.configure(text=f"Battery ({nt_adapter.battery.get()}%)")
                battery_nt_bar.configure(value=nt_adapter.battery.get())
            else:
                connection_quest_nt_indicator.configure(text="Disconnected", bg="red")
                battery_nt_label.configure(text="Battery (0%)")
                battery_nt_bar.configure(value=0)
                if time() - nt_adapter.time_of_last_timestamp_update < nt_adapter.TIME_TILL_GIVE_UP:
                    self.restart_questnav()
                    print("Attempting restart")
                else:
                    if time() - self.reconnect_start_time > 3:
                        nt_adapter.try_reconnect()
                        self.reconnect_start_time = time()
                        print("Attepting reconnect")
                    
        print("ADB adapter thread exiting cleanly")
        nt_adapter.close()

    def run_adb_command(self, *args, timeout=5):
        command = [self.base_command, *args]
        try:
            complete = subprocess.run(command, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
        if complete.returncode != 0:
            print("Command failed!")
        return (
            complete.stdout.decode(),
            complete.stderr.decode(),
            complete.returncode
        )

    def zuck_quest(self, *_):
        result = self.run_adb_command("tcpip", self.port)
        if result[2] == 0:
            zuck_result.configure(text="Success!", bg="green")
        else:
            if "no devices/emulators found" in result[1]:
                print("No device")
                zuck_result.configure(text="Quest not detected!", bg="red")
            else:
                zuck_result.configure(text=result[1], bg="red")
    
    def restart_questnav(self):
        print("Triggering restart!")
        result = self.run_adb_command("shell", "am", "start", "-n", "gg.QuestNav.QuestNav/com.unity3d.player.UnityPlayerGameActivity")
        print(result)
       
        if result == None or "no devices/emulators found" in result[1]:
            print("No devices! Connecting ADB...")
            self.connect_adb()

    def connect_adb(self):
        print("Connecting ADB!")
        result = self.run_adb_command("connect", self.base_ip + ip_end_input.get() + ":" + self.port)
        print(result)
        if result == None: connection_adb_result.configure(text="Connection timed out!", bg="red")
        elif "(10060)" in result[0]: connection_adb_result.configure(text="No response from IP!", bg="red")
        elif "connected to " in result[0]: connection_adb_result.configure(text="Connected", bg="green")
        else: connection_adb_result.configure(text="?")

    def disconnect_adb(self):
        print("Disconnecting ADB!")
        result = self.run_adb_command("disconnect", self.base_ip + ip_end_input.get() + ":" + self.port)
        print(result)
        if "disconnected" in result[0]: connection_adb_result.configure(text="Disconnected", bg="red")
        else: connection_adb_result.configure(text="?")


    def test_adb_connection(self):
        result = self.run_adb_command("shell", "echo", "good")
        return result[0] == "good"


nt_adapter = NTAdapter()
adb_adapter = ADBAdapter()

root = tk.Tk()
root.title("Quest ADB Manager")
root.iconbitmap("mark-zuckerberg.ico")
root.geometry("400x200")
root.attributes('-topmost', True)

root.columnconfigure(0, weight=1)
root.columnconfigure(1, weight=1)
root.rowconfigure(0, weight=1)

# Row 0
header = tk.Label(root, text="Anti-Zuckerberg", font=font.Font(root, size=20))
header.grid(row=0, column=0, sticky="nsew", columnspan=2)

# Row 1
zuck_button = tk.Button(root, text="Setup Remote ADB", command=adb_adapter.zuck_quest)
zuck_button.grid(row=1, column=0, sticky="nsew")
zuck_result = tk.Label(root, text="Not Attempted", bg="white")
zuck_result.grid(row=1, column=1, sticky="nsew")

# Row 2
connection_nt_label = tk.Label(root, text="Connected to NT?")
connection_nt_label.grid(row=2, column=0, sticky="nsew")
connection_nt_button = tk.Button(root, text="Connect", command=lambda *_: nt_adapter.connect())
connection_nt_button.grid(row=2, column=1, sticky="nsew")

# Row 3
connection_quest_nt_label = tk.Label(root, text="Frames on NT")
connection_quest_nt_label.grid(row=3, column=0, sticky="nsew")
connection_quest_nt_indicator = tk.Label(root, text="Waiting...", bg="yellow")
connection_quest_nt_indicator.grid(row=3, column=1, sticky="nsew")

# Row 4
battery_nt_label = tk.Label(root, text="Battery (0%)")
battery_nt_label.grid(row=4, column=0, sticky="nsew")
battery_nt_bar = ttk.Progressbar(root, value=0, maximum=100)
battery_nt_bar.grid(row=4, column=1, sticky="nsew")

# Row 5
ip_end_label = tk.Label(root, text="Quest IP: 10.105.89.")
ip_end_label.grid(row=5, column=0, sticky="nsew")
ip_end_input = tk.Entry(root)
ip_end_input.insert(0, "200")
ip_end_input.grid(row=5, column=1, sticky="nsew")

# Row 6
connection_adb_button = tk.Button(root, text="Connect Remote ADB", command=lambda *_: adb_adapter.connect_adb())
connection_adb_button.grid(row=6, column=0, sticky="nsew")
connection_adb_result = tk.Label(root, text="No NT; Not Attempted", bg="red")
connection_adb_result.grid(row=6, column=1, sticky="nsew")

# Row 7
restart_adb_manual_button = tk.Button(root, text="Restart QuestNav", command=lambda *_: adb_adapter.restart_questnav())
restart_adb_manual_button.grid(row=7, column=0, sticky="nsew")
restart_adb_manual_button = tk.Button(root, text="Disconnect ADB", command=lambda *_: adb_adapter.disconnect_adb())
restart_adb_manual_button.grid(row=7, column=1, sticky="nsew")

nt_adapter.connect()

if __name__ == "__main__":
    adb_adapter.start()
    root.mainloop()          # blocks until window closes
    print("Window closed, stopping thread...")
    stop_event.set()         # signal the thread to exit
    adb_adapter.join(timeout=5)  # wait up to 2s for clean exit
    print("Done")