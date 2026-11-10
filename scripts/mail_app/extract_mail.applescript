-- OPTIONAL, macOS only. Intake through Mail.app instead of Gmail or a folder of .eml files.
-- usage: osascript extract_mail.applescript DAYS OUTDIR ACCOUNT MAILBOX SENDER1 [SENDER2 ...]
--   ACCOUNT / MAILBOX: the Mail.app account name and mailbox (for example "iCloud" and "INBOX").
--   SENDERn: a fragment that must appear in the From header (from your config's sender_match values).
-- Saves each matching email from the last DAYS days as OUTDIR/N.eml and appends one line per
-- email (N, Mail message id, date, sender, subject) to OUTDIR/index.tsv. Read only: it changes
-- nothing in your mailbox. It quits Mail afterwards only if this script launched it.
on run argv
	set nDays to (item 1 of argv) as integer
	set dirP to item 2 of argv
	set acct to item 3 of argv
	set mbName to item 4 of argv
	set fams to items 5 thru -1 of argv
	tell application "System Events" to set wasRunning to (name of processes) contains "Mail"
	tell application "Mail"
		launch
		delay 3
		set d to (current date) - nDays * days
		set mb to mailbox mbName of account acct
		set msgs to (every message of mb whose date received > d)
		set n to 0
		repeat with m in msgs
			set s to sender of m
			set ok to false
			repeat with f in fams
				if s contains (contents of f) then set ok to true
			end repeat
			if ok then
				set n to n + 1
				set src to source of m
				set fh to open for access POSIX file (dirP & "/" & (n as string) & ".eml") with write permission
				set eof of fh to 0
				write src to fh as «class utf8»
				close access fh
				set subj to subject of m
				set mid to (id of m) as string
				set dd to date received of m
				set iso to (year of dd as string) & "-" & text -2 thru -1 of ("0" & ((month of dd) as integer)) & "-" & text -2 thru -1 of ("0" & (day of dd))
				do shell script "printf '%s\t%s\t%s\t%s\t%s\n' " & quoted form of (n as string) & " " & quoted form of mid & " " & quoted form of iso & " " & quoted form of (s as string) & " " & quoted form of (subj as string) & " >> " & quoted form of (dirP & "/index.tsv")
			end if
		end repeat
		if not wasRunning then quit
		return n
	end tell
end run
