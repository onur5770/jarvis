shot 01-off.png
jarvis_start; sleep 0.5; shot 02-sleep.png
jcall SendText "Nasılsın"; jwait speaking; sleep 0.15; shot 03-speaking.png
jwait listening; sleep 0.3; shot 04-listening.png
jcall SendText "Firefox'u kapat"; jwait confirm; sleep 0.5; shot 05-confirm.png
jcall Answer false; jwait listening
