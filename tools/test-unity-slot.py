"""Exercise the slot preflight without opening or closing any editor."""
import runpy
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

probe = runpy.run_path(str(Path(__file__).with_name("unity-slot.py")))
idle = dict(unity=[], ram_mib=8192, commit_mib=4096)
busy = dict(idle, unity=[{"pid": 42, "kind": "interactive"}])


class MachineSlotTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        import os
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = self.root / "LogicAtlas"
        folder.mkdir()
        self.settings = folder / "unity-slots.json"
        self.projects = []
        for i in range(7):
            project = self.root / ("Project-%s" % i)
            (project / "ProjectSettings").mkdir(parents=True)
            (project / "ProjectSettings" / "ProjectVersion.txt").touch()
            self.projects.append(project)
        pc = patch.dict(os.environ, LOCALAPPDATA=tmp.name, COMPUTERNAME="BOX")
        pc.start()
        self.addCleanup(pc.stop)
        os.environ.pop("UNITY_EDITOR_LIMIT", None)
        proj = patch.object(Path, "cwd", return_value=self.projects[-1])
        proj.start()
        self.addCleanup(proj.stop)

    def settings_file(self, **extra):
        import json
        self.settings.write_text(json.dumps(dict(computer="BOX", **extra)))

    def entries(self, count):
        roots = [dict(pid=100+i, kind="batch" if i == 0 else "interactive",
                      project=str(self.projects[i])) for i in range(count)]
        workers = [dict(pid=200+i, parent=100+i, kind="import",
                        project=str(self.projects[i])) for i in range(count)]
        return workers + roots

    def read(self, count):
        return probe["apply_policy"](dict(idle, unity=self.entries(count)), probe["editor_policy"]())

    def declare_game(self, project, game_id, slug):
        import json
        path = project / "Reconstruction" / "project.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(dict(schema=1, game_id=game_id, slug=slug)), encoding="utf-8")

    def test_second_checkout_of_declared_game_cannot_use_another_machine_slot(self):
        self.settings_file(limit=3, second_slot_commit_mib=0)
        self.declare_game(self.projects[0], "pearl-project", "pearl")
        self.declare_game(self.projects[-1], "pearl-project", "short-test-workspace")
        snapshot = self.read(1)
        self.assertEqual(snapshot["editor_wait_reason"], "game_copy_active")
        self.assertIn("unity_present", probe["blockers"](snapshot, 4096))
        self.assertFalse(any("game_id" in row or "project" in row for row in snapshot["unity"]))

    def test_same_live_game_copy_blocks_reuse_but_distinct_games_can_share_machine(self):
        check = probe["editor_wait"]
        rows = self.entries(2)
        self.declare_game(self.projects[0], "match-project", "common-display-name")
        self.declare_game(self.projects[1], "pearl-project", "common-display-name")
        self.assertIsNone(check(rows, self.projects[-1], 3))
        self.assertIsNone(check(rows, self.projects[1], None, using_pid=101))
        self.declare_game(self.projects[0], "pearl-project", "pearl-test-copy")
        self.assertEqual(check(rows, self.projects[-1], 3), "game_copy_active")
        self.assertEqual(check(rows, self.projects[1], None, using_pid=101), "game_copy_active")

    def test_limit_uses_actual_machine_and_per_job_value(self):
        import os
        self.assertEqual(self.read(1)["limit_source"], "default")
        self.settings_file(limit=2, second_slot_commit_mib=8192)
        self.assertTrue(self.read(1)["additional_slot"])
        self.assertEqual(self.read(2)["editor_wait_reason"], "editor_limit")
        os.environ["COMPUTERNAME"] = "OTHER"
        self.assertEqual(self.read(1)["editor_limit"], 1)
        os.environ["UNITY_EDITOR_LIMIT"] = "5"
        data = self.read(4)
        self.assertEqual((data["limit_source"], data["editors_open"], data["editor_limit"]), ("runner",4,5))
        self.assertEqual(probe["blockers"](data, 4096), [])
        self.assertFalse(any("project" in r for r in data["unity"]))
        self.assertIn("unity_present", probe["blockers"](self.read(5),4096))
        os.environ["COMPUTERNAME"] = "BOX"
        self.assertEqual(probe["blockers"](self.read(4),4096), ["low_commit_mib"])
        os.environ["UNITY_EDITOR_LIMIT"] = "1"
        self.assertEqual(self.read(4)["editor_wait_reason"], "editor_limit")
        self.assertEqual(probe["blockers"](self.read(0),4096), [])

    def test_worker_command_line_matches_a_name_argument_only(self):
        parse = probe["editor_fields"]
        root = ["Unity.exe", "-projectPath", str(self.projects[0])]
        for name in ("AssetImportWorkerHW0","AssetImportWorkerHW1","AssetImportWorker0","AssetImportWorker12"):
            self.assertEqual(parse(root+["-name",name,"-batchmode"]),("import",root[2]))
        for args in (["-name","AssetImportWorkerHW"], ["-name","AssetImportWorker77fake"], ["-name"],
                     ["-name","actual","-name","AssetImportWorker0"],["-projectPath","foo"]):
            self.assertEqual(parse(root+args)[0],"unknown")
        self.assertEqual(parse(root+["-batchmode", "-logFile","C:/tmp/foo -name AssetImportWorkerHW0 copy.log"])[0],
                         "batch")
        self.assertEqual(parse(["Unity.exe","-projectPath","C:/Games/AssetImportWorker0"])[0],"interactive")

    def test_windows_quoted_arguments_keep_the_log_separate(self):
        import os
        if os.name != "nt":
            self.skipTest("requires native Windows argument parsing")
        project = str(self.projects[0])
        exe = self.root / "Program Files" / "Editor" / "Unity.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        base = f'"{exe}" "-projectPath" "{project}"'
        parent = dict(pid=1,parent=0,started=1,command=base,image=str(exe))
        for suffix, expected in [
            (' "-name" "AssetImportWorkerHW0"',None),
            (' -name "AssetImportWorker7"',None),
            (' -batchmode -logFile "D:/temp/Foo -name AssetImportWorkerHW0 copy.log"',"duplicate_project")]:
            child=dict(pid=2,parent=1,started=2,command=base+suffix,image=str(exe))
            rows=probe["parse_processes"]([child,parent])
            self.assertEqual(probe["editor_wait"](rows,self.projects[-1],3),expected)
            self.assertTrue(all("command" not in row for row in rows))

    def test_unity_6_child_with_trailing_import_name(self):
        parse = probe["editor_fields"]
        root = ["Unity.exe", "-batchMode", "-noUpm", "-name", "AssetImportWorkerHW0",
                "-projectPath", str(self.projects[0])]
        tail = ["-parentPid", "71", "-nographics", "-name", "AssetImport"]
        self.assertEqual(parse(root+tail, parent=71), ("import",str(self.projects[0])))
        for cmd in (root+tail[:-1]+["Other"], root+tail[2:], root+tail+["-name", "AssetImport"],
                    root+[a for a in tail if a != "-nographics"],
                    root+tail+["-parentPid","71"], root[2:]+tail):
            self.assertEqual(parse(cmd,parent=71)[0],"unknown")
        self.assertEqual(parse(root+tail,parent=84)[0],"unknown")

    def test_unity_6_hardware_d3d12_import_child(self):
        parse = probe["editor_fields"]
        command = ["Unity.exe", "-adb2", "-batchMode", "-noUpm", "-name", "AssetImportWorkerHW0",
                   "-projectPath", str(self.projects[0]), "-parentPid", "71", "-force-d3d12",
                   "-name", "AssetImport"]
        self.assertEqual(parse(command, parent=71), ("import", str(self.projects[0])))
        for flag in ("-adb2", "-batchMode", "-noUpm", "-force-d3d12"):
            with self.subTest(flag=flag):
                self.assertEqual(parse([item for item in command if item != flag], parent=71)[0], "unknown")
        other_worker = ["AssetImportWorker0" if item == "AssetImportWorkerHW0" else item for item in command]
        self.assertEqual(parse(other_worker, parent=71)[0], "unknown")
        self.assertEqual(parse(command, parent=84)[0], "unknown")

    def test_only_confirmed_cli_broker_is_excluded(self):
        import os
        import subprocess
        cli = self.root / "Unity" / "bin" / "unity.exe"
        cli.parent.mkdir(parents=True)
        cli.touch()
        exe = self.root / "Editor" / "Unity.exe"
        exe.parent.mkdir()
        exe.touch()
        flag = "--internal-auth-broker-serve"
        check = probe["cli_broker"]
        self.assertTrue(check(str(cli), [str(cli), flag]))
        for image, args in ((None, [str(cli), flag]), (str(exe), [str(cli), flag]),
                            (str(cli), [str(exe), flag]), (str(exe), [str(exe), flag]),
                            (str(cli), [str(cli), flag, ""]), (str(cli), [str(cli), "-logFile", flag]),
                            (str(cli), [str(cli), "--internal-auth-broker-serve-other"]),
                            (str(cli), [str(cli), flag, "-projectPath", str(self.projects[-1])])):
            with self.subTest(args=args):
                self.assertFalse(check(image, args))
        if os.name == "nt":
            broker = dict(pid=7, parent=1, started=2, image=str(cli),
                          command=subprocess.list2cmdline([str(cli), flag]))
            self.assertEqual(probe["parse_processes"]([broker]), [])
            root = dict(pid=8, parent=1, started=3, image=str(exe), command=subprocess.list2cmdline(
                [str(exe), "-projectPath", str(self.projects[0])]))
            worker = dict(pid=9, parent=8, started=4, image=str(exe), command=root["command"] +
                          ' -batchMode -name "AssetImportWorkerHW0" -parentPid 8 -nographics -name AssetImport')
            rows = probe["parse_processes"]([worker, broker, root])
            self.assertEqual([r["kind"] for r in rows], ["import", "interactive"])
            self.assertEqual(probe["editor_wait"](rows, self.projects[0], 2), "project_busy")
            self.assertIsNone(probe["editor_wait"](rows, self.projects[-1], 2))
            self.assertEqual(probe["editor_wait"](rows, self.projects[-1], 1), "editor_limit")
            extra = broker["command"] + " -projectPath " + subprocess.list2cmdline([str(self.projects[1])])
            for bad in (dict(broker, image=None), dict(broker, image=str(exe)), dict(broker, command=None),
                        dict(broker, command=extra), dict(broker, command=extra, image=None),
                        dict(broker, command=extra, image=str(exe)),
                        {k: v for k, v in root.items() if k != "image"}, dict(root, image=None), dict(root, image=str(cli))):
                self.assertTrue(probe["editor_wait"](probe["parse_processes"]([bad]), self.projects[-1], 2))
        cli.unlink()
        self.assertFalse(check(str(cli), [str(cli), flag]))

    def test_gameview_launch_and_live_project_are_separate_from_capacity(self):
        import os
        import subprocess
        exe = self.root / "Editor" / "Unity.exe"
        exe.parent.mkdir()
        exe.touch()
        project = self.projects[1]
        check = probe["gameview_command"]
        command = [str(exe), "-projectPath", str(project)]
        self.assertIsNone(check(command + ["-logFile", "contains -batchmode text.log"], project))
        for argv in ([], [str(exe)], command + ["-batchMode"], command + ["-NoGraphics"],
                     command + ["-quit"], command + ["-name", "AssetImportWorkerHW0"],
                     command + ["-projectPath", str(project)], ["unity.exe", *command[1:]],
                     [str(exe), "-projectPath", str(self.projects[2])]):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                check(argv, project)
        live = probe["gameview_editor"]
        row = dict(pid=44, parent=1, started=2121, image=str(exe), command=subprocess.list2cmdline(command))
        for pid, rows in ((44, []), (0, [row]), (True, [row]), (55, [row]), (44, [row, row]),
                          (44, [dict(row, image=None)]), (44, [dict(row, command=None)])):
            with self.assertRaises(ValueError):
                live(pid, project, rows)
        if os.name == "nt":
            self.assertEqual(live(44, project, [row]), dict(pid=44, kind="interactive"))
            other = dict(row, pid=45, command=row["command"] + " -batchmode")
            for conflict in ([other, row], [row, other]):
                with self.assertRaisesRegex(ValueError, "project_busy"):
                    live(44, project, conflict)
            self.assertEqual(live(44, project, [row, dict(other, command=subprocess.list2cmdline(
                [str(exe), "-batchMode", "-projectPath", str(self.projects[3])]))])["pid"], 44)
            with self.assertRaises(ValueError):
                live(44, self.projects[3], [row])
            for bad in (dict(row, started=None), dict(row, image=str(exe.parent / "other.exe")),
                        dict(row, command=row["command"] + " -batchmode")):
                with self.assertRaises(ValueError):
                    live(44, project, [bad])

    def test_reused_parent_pid_cannot_own_an_older_importer(self):
        worker, root = self.entries(1)
        worker["started"],root["started"]=2,3
        wait = probe["editor_wait"]
        self.assertEqual(wait([worker,root],self.projects[-1],2),"unmatched_worker")
        root["started"]=1
        self.assertIsNone(wait([worker,root],self.projects[-1],2))

    def test_ambiguous_computer_settings(self):
        self.settings.write_text('{"computer":"BOX","limit":1,"limit":5}')
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            probe["editor_policy"]()

    def test_stable_window_distinguishes_reused_pid(self):
        self.settings_file(limit=5)
        editor = dict(pid=101, project=str(self.projects[0]), kind="batch", started=10)
        for change in (dict(kind="interactive"), dict(started=11), dict(project=str(self.projects[3]))):
            def sample(root):
                return probe["apply_policy"](dict(idle, unity=[root.copy()]),probe["editor_policy"]())
            later = sample(dict(editor, **change))
            seq = iter([sample(editor), later, later, later])
            waits = []
            result = probe["observe"](60,4096,lambda:next(seq),lambda:sum(waits),waits.append,stable_seconds=30)
            self.assertEqual(result["elapsed_s"],45)
            self.assertNotIn("_observation", result)
            self.assertNotIn(str(self.projects[0]), str(result))

    def test_unknown_editor_project_and_worker(self):
        entries = self.entries(4)
        target = self.projects[-1]
        wait = probe["editor_wait"]
        self.assertIsNone(wait(entries,target,5))
        self.assertEqual(wait(entries, self.projects[2],5), "project_busy")
        self.assertEqual(wait(entries+[dict(entries[-1], pid=301)],target,6), "duplicate_project")
        self.assertEqual(wait(entries+[dict(entries[-1], pid=301,kind="unseen")],target,6), "unknown_editor")
        self.assertEqual(wait(entries+[dict(entries[0],pid=301,parent=103)],target,6), "unmatched_worker")
        self.assertEqual(wait(entries+[dict(entries[0],pid=301,parent=999)],target,6), "unmatched_worker")
        self.assertEqual(wait(entries+[entries[0]],target,6), "unknown_editor")
        self.assertTrue(wait(entries,None,5))
        entries[3]["project"] = "relative"
        self.assertTrue(wait(entries,target,5))

    def test_reject_invalid_limits_and_keep_project_policy(self):
        import os
        self.settings_file(limit=5, targets=[str(self.projects[0])])
        self.assertEqual(self.read(1)["editor_limit"], 1)
        self.settings_file(limit=5)
        self.assertTrue(self.read(4)["additional_slot"])
        for bad in [True, 0, -1, 33, 1.5, "2", None]:
            self.settings_file(limit=bad)
            with self.assertRaises(ValueError):
                probe["editor_policy"]()
        self.settings_file(limit=2)
        for bad in ("", "0", "33", "-3", "two", " 2", "02", "1.2"):
            os.environ["UNITY_EDITOR_LIMIT"] = bad
            with self.assertRaises(ValueError):
                probe["editor_policy"]()

    def test_stable_window_tracks_editor_turnover_and_changed_limit(self):
        self.settings_file(limit=5)
        four = self.read(4)
        three = self.read(3)
        lower = dict(three,editor_limit=4)
        seq = iter([four, three, lower, lower, lower])
        waits = []
        result = probe["observe"](90,4096,lambda:next(seq),lambda:sum(waits),waits.append,
                                  stable_seconds=30)
        self.assertEqual((result["status"],result["elapsed_s"]),("recheck_lease",60))


class SlotTests(unittest.TestCase):
    def test_disk_reserve_aggregates_same_volume_and_blocks_insufficient_space(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "new"
            disk = lambda _: SimpleNamespace(free=8192 * 1024**2)
            volumes = probe["storage_budget"]([(out, 3072), (td, 1024)], 4096, disk)
            self.assertEqual(sum(row["planned_mib"] for row in volumes), 4096)
            self.assertFalse(out.exists())
            self.assertEqual(probe["blockers"](dict(idle, volumes=volumes), 4096), [])
            full = probe["storage_budget"]([(out, 3072), (td, 1025)], 4096, disk)
            self.assertIn("low_disk_mib", probe["blockers"](dict(idle, volumes=full), 4096))
            for request in (((out, -1),), ((out, "bad"),)):
                with self.assertRaises(ValueError):
                    probe["storage_budget"](request, 4096, disk)
            with self.assertRaises(ValueError):
                probe["storage_budget"]([], 0, disk)

    def test_scoped_second_slot(self):
        import tempfile
        import os
        import json
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            game, build = workspace / "game", workspace / "build"
            for project in (game, build):
                (project / "ProjectSettings").mkdir(parents=True)
                (project / "ProjectSettings" / "ProjectVersion.txt").touch()
            folder = workspace / "LogicAtlas"
            folder.mkdir()
            settings = folder / "unity-slots.json"
            with patch.dict(os.environ, LOCALAPPDATA=tmp, COMPUTERNAME="DESK"), patch.object(Path, "cwd", return_value=game):
                os.environ.pop("UNITY_EDITOR_LIMIT", None)
                self.assertIsNone(probe["local_policy"]())
                for machine, target in [("OTHER", game), ("DESK", build), ("DESK", game)]:
                    settings.write_text(json.dumps(dict(computer=machine, limit=2, targets=[str(target)])))
                    self.assertEqual(probe["local_policy"](), game.resolve() if machine=="DESK" and target==game else None)
            allowed = probe["second_slot"]
            editor = dict(pid=77, project=str(build), kind="batch")
            child = dict(pid=79, parent=77, project=str(build), kind="import")
            self.assertTrue(allowed([child, editor], game))
            self.assertTrue(allowed([dict(editor, kind="interactive")], game))
            self.assertFalse(allowed([editor], None))
            self.assertFalse(allowed([editor], build))
            for bad in ([child], [editor, dict(child, parent=88)], [editor, dict(child, project=str(game))],
                        [editor, dict(editor, pid=80)], [dict(editor, kind="unknown")],
                        [dict(editor, project=None)], [dict(editor, project="relative")]):
                self.assertFalse(allowed(bad, game))

    def test_second_slot_does_not_skip_memory_or_stability(self):
        permitted = dict(busy, second_slot=True)
        self.assertIn("low_commit_mib", probe["blockers"](dict(permitted, commit_mib=42), 4096))
        waits = []
        seq = iter([permitted, busy, permitted, permitted, permitted])
        result = probe["observe"](60, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                  stable_seconds=30)
        self.assertEqual((result["status"], result["elapsed_s"]), ("recheck_lease", 60))

    def test_separate_commit_budget_for_shared_editor(self):
        blockers = probe["blockers"]
        other = dict(busy, ram_mib=6658, commit_mib=7510, second_slot=True)
        self.assertEqual(blockers(other, 4096), [])
        other["second_slot_commit_mib"] = 10240
        self.assertEqual(blockers(other, 4096), ["low_commit_mib"])
        self.assertEqual(blockers(dict(other, commit_mib=12000), 4096), [])
        self.assertEqual(blockers(dict(other, commit_mib=12000, ram_mib=3900), 4096), ["low_ram_mib"])
        self.assertEqual(blockers(dict(other, unity=[], second_slot=False), 4096), [])
        self.assertEqual(blockers(dict(other, commit_mib=2560, second_slot_commit_mib=1000), 4096), ["low_commit_mib"])

    def test_partial_or_unknown(self):
        for value in (None, {}, dict(idle, commit_mib=None), dict(idle, unity=None)):
            with self.assertRaises((ValueError, AttributeError)):
                probe["blockers"](value, 4096)
        for kind in ("batch", "interactive", "unknown", "import"):
            self.assertEqual(["unity_present"], probe["blockers"](dict(idle, unity=[{"kind": kind}]), 4096))

    def test_headroom(self):
        for field in ("ram_mib", "commit_mib"):
            self.assertEqual(["low_" + field], probe["blockers"](dict(idle, **{field: 4095}), 4096))

    def test_expiry_is_waiting_not_clear(self):
        waits = []
        result = probe["observe"](120, 4096, lambda: busy, lambda: sum(waits), waits.append)
        self.assertEqual((result["status"], sum(waits), len(waits)), ("waiting", 120, 8))
        with self.assertRaises(ValueError):
            probe["observe"](280, 4096, lambda: busy)

    def test_stability_window_restarts_after_a_memory_drop_or_editor(self):
        for transient in (busy, dict(idle, commit_mib=251)):
            waits = []
            seq = iter([idle, transient, idle, idle, idle])
            result = probe["observe"](90, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                      stable_seconds=30)
            self.assertEqual(result["elapsed_s"], 60)
            self.assertEqual(result["stable_s"], 30)
            self.assertEqual(result["status"], "recheck_lease")

    def test_last_clear_sample_is_not_a_stable_window(self):
        waits = []
        seq = iter([busy, busy, idle])
        result = probe["observe"](30, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                  stable_seconds=30)
        self.assertEqual(result["reasons"], ["stability_pending"])
        self.assertEqual(result["status"], "waiting")
        with self.assertRaises(ValueError):
            probe["observe"](10, 4096, lambda: idle, stable_seconds=30)

    def test_busy_process_avoids_repeated_full_probes_but_expiry_is_fresh(self):
        waits, reads = [], []
        def read():
            reads.append(sum(waits))
            return busy if len(reads) == 1 else dict(busy, commit_mib=251)
        result = probe["observe"](120, 4096, read, lambda: sum(waits), waits.append,
                                  still_busy=lambda entries: bool(entries))
        self.assertEqual(reads, [0, 120])
        self.assertEqual(result["reasons"], ["unity_present", "low_commit_mib"])
        self.assertEqual(result["busy_rechecks"], 7)
        self.assertEqual(result["samples"], 2)

    def test_process_disappearance_always_needs_fresh_memory_and_stability(self):
        waits = []
        seq = iter([busy, dict(idle, ram_mib=300), idle, idle, idle])
        result = probe["observe"](120, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                  stable_seconds=30, still_busy=lambda entries: sum(waits) < 30)
        self.assertEqual((result["status"], result["elapsed_s"]), ("recheck_lease", 75))
        self.assertEqual((result["samples"], result["busy_rechecks"]), (5, 1))

    def test_fast_check_is_only_positive_evidence(self):
        check = probe["unity_still_present"]
        with patch.dict("sys.modules", {"psutil": None}):
            self.assertFalse(check(busy["unity"]))
        def process(pid):
            if pid == 42:
                raise OSError("process exited")
            return SimpleNamespace(name=lambda: "Unity.exe" if pid == 77 else "other.exe")
        fake = SimpleNamespace(Process=process, Error=OSError)
        with patch.dict("sys.modules", {"psutil": fake}):
            self.assertFalse(check([{"pid": 42}, {"pid": 73}]))
            self.assertTrue(check([{"pid": 42}, {"pid": 77}]))

    def test_release_requires_lease_recheck(self):
        waits = []
        observations = iter([busy, idle])
        result = probe["observe"](120, 4096, lambda: next(observations), lambda: sum(waits), waits.append)
        self.assertEqual((result["status"], waits), ("recheck_lease", [15]))


if __name__ == "__main__":
    unittest.main()
