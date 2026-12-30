/*
 * Author: Nexterday (https://github.com/Nexterday)
 * Copyright (c) 2026 ETH Zurich
 * License: GNU General Public License v3.0 (GPL-3.0)
 */
package main

import (
	"bytes"
	"crypto/rand"
	"crypto/subtle"
	"encoding/base32"
	"encoding/json"
	"io"
	"log"
	"net/http"
	"os"
	"os/exec"
	"strings"
	"time"
)

const maxBody = 64 * 1024

func envOr(k, fallback string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return fallback
}

func newSetupCode() string {
	b := make([]byte, 10)
	if _, err := rand.Read(b); err != nil {
		log.Fatal(err)
	}
	s := base32.StdEncoding.EncodeToString(b)
	return s[:4] + "-" + s[4:8] + "-" + s[8:12] + "-" + s[12:]
}

func reply(w http.ResponseWriter, status int, ok bool, message string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]any{"ok": ok, "message": message})
}

func main() {
	host := envOr("WIZARD_HOST", "127.0.0.1")
	port := envOr("WIZARD_PORT", "8088")
	uiDir := envOr("WIZARD_UI_DIR", "../ui")
	script := envOr("WIZARD_DEPLOY_SCRIPT", "../bootstrap/deploy.py")
	stampFile := envOr("STAMP_FILE", "/var/lib/seb-server/.wizard-completed")

	if _, err := os.Stat(stampFile); err == nil {
		log.Printf("The setup is complete already (%s). The wizard does not start.", stampFile)
		return
	}
	code := envOr("WIZARD_SETUP_CODE", newSetupCode())
	if f := os.Getenv("SETUP_CODE_FILE"); f != "" {
		if err := os.WriteFile(f, []byte(code+"\n"), 0600); err != nil {
			log.Fatal(err)
		}
	}

	// Checks the setup code, then hands the form to deploy.py and returns its answer.
	handle := func(action string) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			if r.Method != http.MethodPost {
				reply(w, http.StatusMethodNotAllowed, false, "Use POST.")
				return
			}
			given := strings.ToUpper(strings.TrimSpace(r.Header.Get("X-Setup-Code")))
			if subtle.ConstantTimeCompare([]byte(given), []byte(strings.ToUpper(code))) != 1 {
				reply(w, http.StatusUnauthorized, false, "The setup code is wrong. It is shown on the console of the server.")
				return
			}
			body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxBody))
			if err != nil {
				reply(w, http.StatusRequestEntityTooLarge, false, "The request is too large.")
				return
			}
			cmd := exec.Command("python3", script, action)
			cmd.Stdin = bytes.NewReader(body)
			cmd.Stderr = os.Stderr
			out, err := cmd.Output()
			var result struct {
				OK      bool   `json:"ok"`
				Message string `json:"message"`
			}
			if err != nil || json.Unmarshal(out, &result) != nil {
				reply(w, http.StatusInternalServerError, false, "The setup script failed. See the log of the wizard.")
				return
			}
			reply(w, http.StatusOK, result.OK, result.Message)
			if action == "deploy" && result.OK && os.Getenv("EXIT_ON_DEPLOY") == "1" {
				go func() {
					time.Sleep(1500 * time.Millisecond)
					os.Exit(0)
				}()
			}
		}
	}

	mux := http.NewServeMux()
	mux.Handle("/", http.FileServer(http.Dir(uiDir)))
	mux.HandleFunc("/api/test-lms", handle("test-lms"))
	mux.HandleFunc("/api/deploy", handle("deploy"))

	server := &http.Server{Addr: host + ":" + port, Handler: mux, ReadHeaderTimeout: 10 * time.Second}
	log.Printf("SEB Server 3.0 Setup Wizard: http://%s", server.Addr)
	log.Printf("Setup code: %s", code)
	log.Fatal(server.ListenAndServe())
}
