const form = document.getElementById("upload-form");
const input = document.getElementById("document");
const dropzone = document.getElementById("dropzone");
const fileLabel = document.getElementById("file-label");
const fileStatus = document.getElementById("file-status");
const scanButton = document.getElementById("scan-button");
const categoryInputs = Array.from(document.querySelectorAll('input[name="categories"]'));
const scopeStatus = document.getElementById("scope-status");
const encryptedInput = document.getElementById("encrypted-document");
const unlockPassword = document.getElementById("decrypt-password");
const unlockPasswordLabel = document.getElementById("decrypt-password-label");
const unlockButton = document.getElementById("decrypt-button");
const maxBytes = 10 * 1024 * 1024;

function formatSize(bytes) {
  if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function showFile(file) {
  if (!file) {
    fileLabel.textContent = "Drop a file here or browse";
    fileStatus.textContent = "No file selected";
    fileStatus.className = "file-status";
    return;
  }
  const extension = file.name.split(".").pop().toLowerCase();
  if (!["pdf", "txt", "docx"].includes(extension)) {
    input.value = "";
    fileLabel.textContent = "Drop a file here or browse";
    fileStatus.textContent = "Choose a PDF, TXT, or DOCX file.";
    fileStatus.className = "file-status file-error";
    return;
  }
  if (file.size > maxBytes) {
    input.value = "";
    fileLabel.textContent = "Drop a file here or browse";
    fileStatus.textContent = "The file is larger than 10 MB.";
    fileStatus.className = "file-status file-error";
    return;
  }
  fileLabel.textContent = file.name;
  fileStatus.textContent = extension.toUpperCase() + " document · " + formatSize(file.size) + " · ready to scan";
  fileStatus.className = "file-status file-ready";
}

function updateScopeStatus() {
  if (!scopeStatus) return;
  const selected = categoryInputs.filter((checkbox) => checkbox.checked).length;
  if (selected === categoryInputs.length) {
    scopeStatus.textContent = "All five PII categories are selected.";
    scopeStatus.className = "scope-status scope-status-complete";
  } else if (selected === 0) {
    scopeStatus.textContent = "Select at least one category to continue.";
    scopeStatus.className = "scope-status scope-status-error";
  } else {
    scopeStatus.textContent = selected + " of five categories selected.";
    scopeStatus.className = "scope-status";
  }
}

if (input) input.addEventListener("change", () => showFile(input.files[0]));

categoryInputs.forEach((checkbox) => checkbox.addEventListener("change", updateScopeStatus));
const selectAllButton = document.getElementById("select-all");
const clearAllButton = document.getElementById("clear-all");
if (selectAllButton) {
  selectAllButton.addEventListener("click", () => {
    categoryInputs.forEach((checkbox) => { checkbox.checked = true; });
    updateScopeStatus();
  });
}
if (clearAllButton) {
  clearAllButton.addEventListener("click", () => {
    categoryInputs.forEach((checkbox) => { checkbox.checked = false; });
    updateScopeStatus();
  });
}
updateScopeStatus();

function updateUnlockControls() {
  const hasEncryptedFile = Boolean(encryptedInput && encryptedInput.files.length);
  if (unlockPassword) {
    unlockPassword.hidden = !hasEncryptedFile;
    unlockPassword.disabled = !hasEncryptedFile;
    if (!hasEncryptedFile) unlockPassword.value = "";
  }
  if (unlockPasswordLabel) unlockPasswordLabel.hidden = !hasEncryptedFile;
  if (unlockButton) unlockButton.hidden = !hasEncryptedFile;
}

if (encryptedInput) {
  encryptedInput.addEventListener("change", updateUnlockControls);
  updateUnlockControls();
}

if (dropzone && input) {
  ["dragenter", "dragover"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.add("is-dragging");
    });
  });
  ["dragleave", "drop"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("is-dragging");
    });
  });
  dropzone.addEventListener("drop", (event) => {
    const file = event.dataTransfer.files[0];
    if (!file) return;
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    showFile(file);
  });
}

if (form && scanButton) {
  form.addEventListener("submit", (event) => {
    if (!categoryInputs.some((checkbox) => checkbox.checked)) {
      event.preventDefault();
      updateScopeStatus();
      const firstCategory = categoryInputs[0];
      if (firstCategory) firstCategory.focus();
      return;
    }
    if (!input.files.length) {
      event.preventDefault();
      fileStatus.textContent = "Choose a PDF or TXT file before scanning.";
      fileStatus.className = "file-status file-error";
      input.focus();
      return;
    }
    const password = document.getElementById("original-password");
    const confirm = document.getElementById("original-password-confirm");
    if (password && confirm && (password.value || confirm.value)) {
      if (password.value.length < 12) {
        event.preventDefault();
        password.setCustomValidity("Use at least 12 characters for the passphrase.");
        password.reportValidity();
        password.addEventListener("input", () => password.setCustomValidity(""), { once: true });
        return;
      }
      if (password.value !== confirm.value) {
        event.preventDefault();
        confirm.setCustomValidity("The passphrases do not match.");
        confirm.reportValidity();
        confirm.addEventListener("input", () => confirm.setCustomValidity(""), { once: true });
        return;
      }
    }
    scanButton.disabled = true;
    scanButton.setAttribute("aria-busy", "true");
    scanButton.querySelector("span:first-child").textContent = "Scanning locally…";
    scanButton.querySelector(".button-arrow").textContent = "•";
  });
}
