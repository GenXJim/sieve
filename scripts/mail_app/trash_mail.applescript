-- OPTIONAL, macOS only. Moves finished newsletter issues to the Trash in Mail.app.
-- usage: osascript trash_mail.applescript IDFILE MODE LOGFILE ACCOUNT MAILBOX TRASHBOX SENDER1 [SENDER2 ...]
--   IDFILE:  one Mail message id per line (from the index.tsv that extract_mail.applescript writes)
--   MODE:    "dry" (report only, moves nothing) or "trash" (moves to the Trash mailbox)
--   LOGFILE: every move is appended here (time, id, date, subject)
--   ACCOUNT / MAILBOX / TRASHBOX: for example "iCloud", "INBOX", "Trash"
--   SENDERn: a message is only touched if its From header contains one of these fragments.
-- Safety: moves to the Trash only (restorable), never empties the Trash, never touches a
-- message whose sender is not on the list. Always run "dry" first and check the count.
on run argv
	set idPath to item 1 of argv
	set mode to item 2 of argv
	set logPath to item 3 of argv
	set acct to item 4 of argv
	set mbName to item 5 of argv
	set tbName to item 6 of argv
	set fams to items 7 thru -1 of argv
	set ids to paragraphs of (read POSIX file idPath as «class utf8»)
	set moved to 0
	set skipped to 0
	set missing to 0
	tell application "System Events" to set wasRunning to (name of processes) contains "Mail"
	tell application "Mail"
		launch
		delay 2
		set mb to mailbox mbName of account acct
		set tb to mailbox tbName of account acct
		repeat with raw in ids
			set theId to contents of raw
			if theId is not "" then
				set found to (every message of mb whose id is (theId as integer))
				if (count of found) is 0 then
					set missing to missing + 1
				else
					set m to item 1 of found
					set s to sender of m
					set ok to false
					repeat with f in fams
						if s contains (contents of f) then set ok to true
					end repeat
					if not ok then
						set skipped to skipped + 1
					else if mode is "trash" then
						set subj to subject of m
						set d to date received of m
						move m to tb
						set moved to moved + 1
						do shell script "printf '%s\\t%s\\t%s\\t%s\\n' " & quoted form of ((do shell script "date +%FT%T")) & " " & quoted form of theId & " " & quoted form of (d as string) & " " & quoted form of subj & " >> " & quoted form of logPath
					else
						set moved to moved + 1
					end if
				end if
			end if
		end repeat
		if not wasRunning then quit
	end tell
	return mode & ": matched " & moved & ", skipped (sender not on the list) " & skipped & ", not found " & missing
end run
