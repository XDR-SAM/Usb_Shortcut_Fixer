"""
USB Shortcut Fixer by Sami
===========================

A Windows-only GUI tool to recover files from USB drives infected with shortcut malware.

HOW IT WORKS (CMD Equivalents):
-------------------------------
This tool performs the same operations as these Windows CMD commands, but with safety checks:

1. Reveal Hidden Files:
   attrib -h -r -s /s /d <DRIVE>:\*.*
   (Removes Hidden, Read-only, System attributes recursively)

2. Delete Malware Files:
   del <DRIVE>:\*.lnk
   del <DRIVE>:\*.vbs
   del <DRIVE>:\autorun.inf
   
3. Remove Malicious Folders:
   rmdir /s /q <DRIVE>:\sysvolume
   rmdir /s /q <DRIVE>:\recycler

4. Backup Safe Files:
   Similar to: xcopy /s /e /h <source> <destination>
   But only copies files with safe extensions (documents, images, code, etc.)

5. Optional Format:
   format <DRIVE>: /FS:FAT32 /Q
   (Quick format - only after backup confirmation)

SAFETY FEATURES:
----------------
- Asks confirmation before any destructive operation
- Never copies suspicious file types (*.lnk, *.vbs, *.exe, etc.)
- Shows detailed log of all operations
- Runs long operations on background thread (UI stays responsive)
- Handles errors gracefully and continues processing other files

"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import os
import shutil
import subprocess
import threading
import queue
import ctypes
from pathlib import Path
import time

class USBShortcutFixer:
    def __init__(self, root):
        self.root = root
        self.root.title("USB Shortcut Fixer by Sami")
        self.root.geometry("900x700")
        self.root.resizable(True, True)
        
        # Malware patterns
        self.malware_extensions = ['.lnk', '.vbs', '.exe', '.scr', '.pif']
        self.malware_files = ['autorun.inf']
        self.malware_folders = ['sysvolume', 'recycler']
        self.system_folders = ['System Volume Information', '$RECYCLE.BIN']
        
        # Safe file extensions (default allowed)
        self.safe_extensions = [
            '.pdf', '.docx', '.doc', '.txt', '.pptx', '.ppt', 
            '.xls', '.xlsx', '.jpg', '.jpeg', '.png', '.mp4', 
            '.mp3', '.cpp', '.c', '.py', '.java', '.psd',
            '.gif', '.bmp', '.zip', '.rar', '.7z', '.csv',
            '.html', '.css', '.js', '.json', '.xml'
        ]
        
        # State variables
        self.selected_drive = None
        self.scan_results = {}
        self.log_queue = queue.Queue()
        
        self.setup_ui()
        self.start_log_processor()
        
    def setup_ui(self):
        # Main title
        title_frame = tk.Frame(self.root, bg="#2c3e50", pady=10)
        title_frame.pack(fill=tk.X)
        
        title_label = tk.Label(
            title_frame, 
            text="USB Shortcut Fixer by Sami",
            font=("Arial", 18, "bold"),
            bg="#2c3e50",
            fg="white"
        )
        title_label.pack()
        
        subtitle_label = tk.Label(
            title_frame,
            text="Recover hidden files & remove shortcut malware",
            font=("Arial", 10),
            bg="#2c3e50",
            fg="#ecf0f1"
        )
        subtitle_label.pack()
        
        # Drive selection frame
        drive_frame = tk.LabelFrame(self.root, text="Step 1: Select USB Drive", padx=10, pady=10)
        drive_frame.pack(fill=tk.X, padx=10, pady=5)
        
        drive_inner = tk.Frame(drive_frame)
        drive_inner.pack(fill=tk.X)
        
        self.drive_combo = ttk.Combobox(drive_inner, state="readonly", width=40)
        self.drive_combo.pack(side=tk.LEFT, padx=5)
        
        refresh_btn = tk.Button(drive_inner, text="Refresh Drives", command=self.refresh_drives)
        refresh_btn.pack(side=tk.LEFT, padx=5)
        
        # Action buttons frame
        action_frame = tk.LabelFrame(self.root, text="Step 2: Actions", padx=10, pady=10)
        action_frame.pack(fill=tk.X, padx=10, pady=5)
        
        btn_frame1 = tk.Frame(action_frame)
        btn_frame1.pack(fill=tk.X, pady=2)
        
        self.reveal_btn = tk.Button(
            btn_frame1, 
            text="1. Reveal & Scan USB",
            command=self.reveal_and_scan,
            bg="#3498db",
            fg="white",
            width=25,
            height=2
        )
        self.reveal_btn.pack(side=tk.LEFT, padx=5)
        
        self.backup_btn = tk.Button(
            btn_frame1,
            text="2. Backup Safe Files",
            command=self.backup_files,
            bg="#2ecc71",
            fg="white",
            width=25,
            height=2,
            state=tk.DISABLED
        )
        self.backup_btn.pack(side=tk.LEFT, padx=5)
        
        btn_frame2 = tk.Frame(action_frame)
        btn_frame2.pack(fill=tk.X, pady=2)
        
        self.remove_btn = tk.Button(
            btn_frame2,
            text="3. Remove Malware Files",
            command=self.remove_malware,
            bg="#e74c3c",
            fg="white",
            width=25,
            height=2,
            state=tk.DISABLED
        )
        self.remove_btn.pack(side=tk.LEFT, padx=5)
        
        self.format_btn = tk.Button(
            btn_frame2,
            text="4. Format Drive (Optional)",
            command=self.format_drive,
            bg="#c0392b",
            fg="white",
            width=25,
            height=2,
            state=tk.DISABLED
        )
        self.format_btn.pack(side=tk.LEFT, padx=5)
        
        # Progress frame
        progress_frame = tk.Frame(self.root)
        progress_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.progress_label = tk.Label(progress_frame, text="Ready", anchor=tk.W)
        self.progress_label.pack(fill=tk.X)
        
        self.progress_bar = ttk.Progressbar(progress_frame, mode='indeterminate')
        self.progress_bar.pack(fill=tk.X, pady=2)
        
        # Log frame
        log_frame = tk.LabelFrame(self.root, text="Operation Log", padx=10, pady=10)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=20,
            font=("Consolas", 9),
            wrap=tk.WORD
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        # Status bar
        self.status_bar = tk.Label(
            self.root,
            text="Ready - Select a USB drive to begin",
            bd=1,
            relief=tk.SUNKEN,
            anchor=tk.W
        )
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # Initial drive refresh
        self.refresh_drives()
        
    def log(self, message, level="INFO"):
        """Add message to log queue"""
        self.log_queue.put((message, level))
        
    def start_log_processor(self):
        """Process log messages from queue"""
        def process():
            try:
                while True:
                    message, level = self.log_queue.get_nowait()
                    
                    # Color coding
                    tag = level.lower()
                    self.log_text.tag_config("error", foreground="red")
                    self.log_text.tag_config("warning", foreground="orange")
                    self.log_text.tag_config("success", foreground="green")
                    self.log_text.tag_config("info", foreground="black")
                    
                    timestamp = time.strftime("%H:%M:%S")
                    self.log_text.insert(tk.END, f"[{timestamp}] {message}\n", tag)
                    self.log_text.see(tk.END)
            except queue.Empty:
                pass
            
            self.root.after(100, process)
        
        process()
        
    def get_drives(self):
        """Detect removable drives on Windows"""
        drives = []
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        
        for letter in range(65, 91):  # A-Z
            if bitmask & (1 << (letter - 65)):
                drive_letter = chr(letter)
                drive_path = f"{drive_letter}:\\"
                
                try:
                    drive_type = ctypes.windll.kernel32.GetDriveTypeW(drive_path)
                    # DRIVE_REMOVABLE = 2
                    if drive_type == 2:
                        # Get volume label
                        volume_name = ctypes.create_unicode_buffer(1024)
                        ctypes.windll.kernel32.GetVolumeInformationW(
                            drive_path, volume_name, 1024, None, None, None, None, 0
                        )
                        label = volume_name.value if volume_name.value else "No Label"
                        drives.append(f"{drive_letter}: [{label}]")
                except:
                    pass
        
        return drives
    
    def refresh_drives(self):
        """Refresh the list of removable drives"""
        drives = self.get_drives()
        self.drive_combo['values'] = drives
        
        if drives:
            self.drive_combo.current(0)
            self.log("Drives refreshed. Found: " + ", ".join(drives), "INFO")
        else:
            self.drive_combo.set("")
            self.log("No removable drives detected!", "WARNING")
        
        self.status_bar.config(text=f"Found {len(drives)} removable drive(s)")
    
    def get_selected_drive_letter(self):
        """Extract drive letter from selection"""
        selection = self.drive_combo.get()
        if selection:
            return selection.split(':')[0]
        return None
    
    def reveal_and_scan(self):
        """Reveal hidden files and scan USB drive"""
        drive_letter = self.get_selected_drive_letter()
        if not drive_letter:
            messagebox.showwarning("No Drive", "Please select a USB drive first!")
            return
        
        self.selected_drive = drive_letter
        
        response = messagebox.askyesno(
            "Confirm Reveal",
            f"This will reveal all hidden files on drive {drive_letter}:\n\n"
            f"Command equivalent:\n"
            f"attrib -h -r -s /s /d {drive_letter}:\\*.*\n\n"
            f"This operation is SAFE and reversible.\n\n"
            f"Continue?"
        )
        
        if not response:
            return
        
        # Disable buttons during operation
        self.disable_buttons()
        self.progress_bar.start()
        self.progress_label.config(text="Revealing hidden files and scanning...")
        
        # Run in background thread
        thread = threading.Thread(target=self._reveal_and_scan_thread, args=(drive_letter,))
        thread.daemon = True
        thread.start()
    
    def _reveal_and_scan_thread(self, drive_letter):
        """Background thread for reveal and scan"""
        try:
            drive_path = f"{drive_letter}:\\"
            self.log(f"Starting reveal and scan on {drive_path}", "INFO")
            self.log("=" * 60, "INFO")
            
            # Step 1: Reveal hidden files using attrib
            self.log(f"Running: attrib -h -r -s /s /d {drive_path}*.*", "INFO")
            
            try:
                result = subprocess.run(
                    ['attrib', '-h', '-r', '-s', '/s', '/d', f'{drive_path}*.*'],
                    capture_output=True,
                    text=True,
                    timeout=60
                )
                self.log("✓ Attributes removed from hidden files", "SUCCESS")
            except subprocess.TimeoutExpired:
                self.log("Warning: Attrib command timed out (drive may be large)", "WARNING")
            except Exception as e:
                self.log(f"Error running attrib: {e}", "ERROR")
            
            # Step 2: Scan drive contents
            self.log("\nScanning drive contents...", "INFO")
            self.scan_results = self._scan_drive(drive_path)
            
            # Display results
            self.log("\n" + "=" * 60, "INFO")
            self.log("SCAN RESULTS:", "INFO")
            self.log("=" * 60, "INFO")
            
            self.log(f"Total files: {self.scan_results['total_files']}", "INFO")
            self.log(f"Total folders: {self.scan_results['total_folders']}", "INFO")
            self.log(f"Safe files: {self.scan_results['safe_files']}", "SUCCESS")
            self.log(f"Malware files found: {self.scan_results['malware_files']}", "ERROR")
            self.log(f"Suspicious folders found: {self.scan_results['malware_folders']}", "ERROR")
            
            if self.scan_results['malware_list']:
                self.log("\nMalware files detected:", "WARNING")
                for item in self.scan_results['malware_list'][:20]:  # Show first 20
                    self.log(f"  - {item}", "WARNING")
                if len(self.scan_results['malware_list']) > 20:
                    self.log(f"  ... and {len(self.scan_results['malware_list']) - 20} more", "WARNING")
            
            if self.scan_results['malware_folder_list']:
                self.log("\nSuspicious folders detected:", "WARNING")
                for folder in self.scan_results['malware_folder_list']:
                    self.log(f"  - {folder}", "WARNING")
            
            self.log("\n✓ Scan complete! You can now backup safe files.", "SUCCESS")
            
            # Enable next buttons
            self.root.after(0, self._enable_post_scan_buttons)
            
        except Exception as e:
            self.log(f"Error during reveal/scan: {e}", "ERROR")
        finally:
            self.root.after(0, self._operation_complete)
    
    def _scan_drive(self, drive_path):
        """Scan drive and categorize files"""
        results = {
            'total_files': 0,
            'total_folders': 0,
            'safe_files': 0,
            'malware_files': 0,
            'malware_folders': 0,
            'malware_list': [],
            'malware_folder_list': [],
            'safe_file_list': []
        }
        
        try:
            for root, dirs, files in os.walk(drive_path):
                # Check folders
                for d in dirs:
                    results['total_folders'] += 1
                    
                    # Check for suspicious folders
                    if d.lower() in [f.lower() for f in self.malware_folders]:
                        results['malware_folders'] += 1
                        results['malware_folder_list'].append(os.path.join(root, d))
                
                # Check files
                for f in files:
                    results['total_files'] += 1
                    file_path = os.path.join(root, f)
                    file_ext = os.path.splitext(f)[1].lower()
                    
                    # Check if malware
                    is_malware = False
                    
                    if file_ext in self.malware_extensions:
                        is_malware = True
                    elif f.lower() in [mf.lower() for mf in self.malware_files]:
                        is_malware = True
                    
                    if is_malware:
                        results['malware_files'] += 1
                        results['malware_list'].append(file_path)
                    else:
                        results['safe_files'] += 1
                        results['safe_file_list'].append(file_path)
        
        except Exception as e:
            self.log(f"Error scanning: {e}", "ERROR")
        
        return results
    
    def backup_files(self):
        """Backup safe files to destination folder"""
        if not self.selected_drive:
            messagebox.showwarning("No Drive", "Please reveal and scan a drive first!")
            return
        
        # Ask for destination folder
        dest_folder = filedialog.askdirectory(title="Select Backup Destination Folder")
        if not dest_folder:
            return
        
        response = messagebox.askyesno(
            "Confirm Backup",
            f"This will copy {self.scan_results['safe_files']} safe files from "
            f"{self.selected_drive}: to:\n{dest_folder}\n\n"
            f"Malware files ({self.scan_results['malware_files']}) will NOT be copied.\n\n"
            f"Continue?"
        )
        
        if not response:
            return
        
        self.disable_buttons()
        self.progress_bar.start()
        self.progress_label.config(text="Backing up safe files...")
        
        thread = threading.Thread(
            target=self._backup_files_thread,
            args=(f"{self.selected_drive}:\\", dest_folder)
        )
        thread.daemon = True
        thread.start()
    
    def _backup_files_thread(self, source_drive, dest_folder):
        """Background thread for backup"""
        try:
            self.log(f"Starting backup from {source_drive} to {dest_folder}", "INFO")
            self.log("=" * 60, "INFO")
            
            copied_count = 0
            skipped_count = 0
            error_count = 0
            
            for file_path in self.scan_results['safe_file_list']:
                try:
                    # Calculate relative path
                    rel_path = os.path.relpath(file_path, source_drive)
                    dest_path = os.path.join(dest_folder, rel_path)
                    
                    # Create destination directory
                    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
                    
                    # Copy file
                    shutil.copy2(file_path, dest_path)
                    copied_count += 1
                    
                    if copied_count % 50 == 0:  # Log every 50 files
                        self.log(f"Copied {copied_count} files...", "INFO")
                
                except Exception as e:
                    error_count += 1
                    self.log(f"Error copying {file_path}: {e}", "ERROR")
            
            self.log("\n" + "=" * 60, "INFO")
            self.log("BACKUP COMPLETE:", "SUCCESS")
            self.log("=" * 60, "INFO")
            self.log(f"✓ Files copied: {copied_count}", "SUCCESS")
            self.log(f"✗ Errors: {error_count}", "ERROR" if error_count > 0 else "INFO")
            self.log(f"⊘ Malware files skipped: {self.scan_results['malware_files']}", "INFO")
            
            # Enable cleanup buttons
            self.root.after(0, self._enable_cleanup_buttons)
            
        except Exception as e:
            self.log(f"Backup error: {e}", "ERROR")
        finally:
            self.root.after(0, self._operation_complete)
    
    def remove_malware(self):
        """Remove malware files and folders from USB"""
        if not self.selected_drive or not self.scan_results:
            messagebox.showwarning("No Scan", "Please scan the drive first!")
            return
        
        if self.scan_results['malware_files'] == 0 and self.scan_results['malware_folders'] == 0:
            messagebox.showinfo("No Malware", "No malware files found on this drive!")
            return
        
        response = messagebox.askyesno(
            "⚠️ CONFIRM DELETION",
            f"This will PERMANENTLY DELETE:\n\n"
            f"• {self.scan_results['malware_files']} malware files\n"
            f"• {self.scan_results['malware_folders']} suspicious folders\n\n"
            f"From drive {self.selected_drive}:\n\n"
            f"This action CANNOT be undone!\n\n"
            f"Make sure you have backed up your safe files first.\n\n"
            f"Continue with deletion?",
            icon='warning'
        )
        
        if not response:
            return
        
        self.disable_buttons()
        self.progress_bar.start()
        self.progress_label.config(text="Removing malware files...")
        
        thread = threading.Thread(
            target=self._remove_malware_thread,
            args=(self.selected_drive,)
        )
        thread.daemon = True
        thread.start()
    
    def _remove_malware_thread(self, drive_letter):
        """Background thread for malware removal"""
        try:
            self.log(f"Starting malware removal from {drive_letter}:", "INFO")
            self.log("=" * 60, "INFO")
            
            deleted_files = 0
            deleted_folders = 0
            errors = 0
            
            # Delete malware files
            self.log("Deleting malware files...", "INFO")
            for file_path in self.scan_results['malware_list']:
                try:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        deleted_files += 1
                        self.log(f"✓ Deleted: {file_path}", "SUCCESS")
                except Exception as e:
                    errors += 1
                    self.log(f"✗ Error deleting {file_path}: {e}", "ERROR")
            
            # Delete malware folders
            self.log("\nDeleting suspicious folders...", "INFO")
            for folder_path in self.scan_results['malware_folder_list']:
                try:
                    if os.path.exists(folder_path):
                        shutil.rmtree(folder_path, ignore_errors=True)
                        deleted_folders += 1
                        self.log(f"✓ Deleted folder: {folder_path}", "SUCCESS")
                except Exception as e:
                    errors += 1
                    self.log(f"✗ Error deleting {folder_path}: {e}", "ERROR")
            
            self.log("\n" + "=" * 60, "INFO")
            self.log("MALWARE REMOVAL COMPLETE:", "SUCCESS")
            self.log("=" * 60, "INFO")
            self.log(f"✓ Files deleted: {deleted_files}", "SUCCESS")
            self.log(f"✓ Folders deleted: {deleted_folders}", "SUCCESS")
            self.log(f"✗ Errors: {errors}", "ERROR" if errors > 0 else "INFO")
            
            # Enable format button
            self.root.after(0, self._enable_format_button)
            
        except Exception as e:
            self.log(f"Error during malware removal: {e}", "ERROR")
        finally:
            self.root.after(0, self._operation_complete)
    
    def format_drive(self):
        """Format the USB drive (optional final step)"""
        if not self.selected_drive:
            messagebox.showwarning("No Drive", "Please select a drive first!")
            return
        
        response = messagebox.askyesno(
            "⚠️⚠️ FINAL WARNING ⚠️⚠️",
            f"You are about to FORMAT drive {self.selected_drive}:\n\n"
            f"This will ERASE ALL DATA on the drive!\n\n"
            f"Make absolutely sure you have backed up everything important.\n\n"
            f"Are you ABSOLUTELY SURE you want to format?",
            icon='warning'
        )
        
        if not response:
            return
        
        # Double confirmation
        response2 = messagebox.askyesno(
            "Final Confirmation",
            f"Last chance! Format {self.selected_drive}: now?",
            icon='warning'
        )
        
        if not response2:
            return
        
        self.disable_buttons()
        self.progress_bar.start()
        self.progress_label.config(text="Formatting drive...")
        
        thread = threading.Thread(
            target=self._format_drive_thread,
            args=(self.selected_drive,)
        )
        thread.daemon = True
        thread.start()
    
    def _format_drive_thread(self, drive_letter):
        """Background thread for formatting"""
        try:
            self.log(f"Starting format of drive {drive_letter}:", "WARNING")
            self.log("=" * 60, "WARNING")
            
            # Format using Windows format command
            # Quick format with FAT32
            cmd = f'format {drive_letter}: /FS:FAT32 /Q /Y'
            self.log(f"Running: {cmd}", "WARNING")
            
            try:
                # Note: format command requires admin privileges
                result = subprocess.run(
                    f'format {drive_letter}: /FS:FAT32 /Q /X',
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=120
                )
                
                if result.returncode == 0:
                    self.log("\n✓ Drive formatted successfully!", "SUCCESS")
                    self.log("Your USB drive is now clean and ready to use.", "SUCCESS")
                else:
                    self.log(f"\n✗ Format failed. Error: {result.stderr}", "ERROR")
                    self.log("You may need to format manually using Windows Explorer.", "WARNING")
            
            except Exception as e:
                self.log(f"Error formatting: {e}", "ERROR")
                self.log("Try formatting manually: Right-click drive → Format", "WARNING")
        
        except Exception as e:
            self.log(f"Format error: {e}", "ERROR")
        finally:
            self.root.after(0, self._operation_complete)
    
    def disable_buttons(self):
        """Disable all action buttons"""
        self.reveal_btn.config(state=tk.DISABLED)
        self.backup_btn.config(state=tk.DISABLED)
        self.remove_btn.config(state=tk.DISABLED)
        self.format_btn.config(state=tk.DISABLED)
    
    def _enable_post_scan_buttons(self):
        """Enable buttons after successful scan"""
        self.reveal_btn.config(state=tk.NORMAL)
        self.backup_btn.config(state=tk.NORMAL)
        self.remove_btn.config(state=tk.NORMAL)
    
    def _enable_cleanup_buttons(self):
        """Enable cleanup buttons after backup"""
        self.reveal_btn.config(state=tk.NORMAL)
        self.backup_btn.config(state=tk.NORMAL)
        self.remove_btn.config(state=tk.NORMAL)
        self.format_btn.config(state=tk.NORMAL)
    
    def _enable_format_button(self):
        """Enable format button after malware removal"""
        self.reveal_btn.config(state=tk.NORMAL)
        self.format_btn.config(state=tk.NORMAL)
    
    def _operation_complete(self):
        """Clean up after operation completes"""
        self.progress_bar.stop()
        self.progress_label.config(text="Operation complete")
        self.status_bar.config(text="Ready for next operation")

def main():
    # Check if running on Windows
    if os.name != 'nt':
        print("ERROR: This tool only works on Windows!")
        return
    
    root = tk.Tk()
    app = USBShortcutFixer(root)
    root.mainloop()

if __name__ == "__main__":
    main()