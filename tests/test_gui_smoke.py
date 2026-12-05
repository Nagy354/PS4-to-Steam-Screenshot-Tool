"""Headless smoke test: build the App, poke a few widgets/methods, destroy it."""
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import ps4_to_steam_gui as gui

# messagebox.showerror opens a real modal dialog that blocks forever with
# no user present to dismiss it - stub it out for this headless test.
gui.messagebox.showerror = lambda *a, **k: None

app = gui.App()
app.update()

assert app.steam_path_var.get(), "steam path should have a default"
_ = app.user_id_combo["values"]  # just confirm this doesn't raise

# exercise validation path without a real Steam folder
app.app_id_var.set("not-a-number")
ok = app._validate_inputs()
assert ok is False, "non-numeric app id should fail validation"

app.app_id_var.set("268910")
app.user_id_var.set("12345678")
app.steam_path_var.set("/tmp/ps4_test/Steam")
app.source_folder_var.set("/tmp/ps4_test/source")
ok2 = app._validate_inputs()
assert ok2 is True, f"valid inputs should pass validation, got {ok2}"

app._log("hello from smoke test")
app._log_queue.put(("progress", 3, 4))
app.convert_btn.configure(state="disabled")
app._log_queue.put(("finished",))
app._drain_log_queue(reschedule=False)
app.update()
content = app.log_text.get("1.0", "end")
assert "hello from smoke test" in content, "log queue should populate the text widget"
assert app.progress["value"] == 3 and app.progress["maximum"] == 4, "progress should update via the queue"
assert str(app.convert_btn["state"]) == "normal", "finished message should re-enable the button"

app.destroy()
print("GUI SMOKE TEST PASSED")
