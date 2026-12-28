package main

import (
	"strings"
	"testing"
)

func TestParseDriverRefusesOtherDatabasesWithoutTheirPassword(t *testing.T) {
	_, _, err := parseDriver("other://root:s3cret@localhost:3306/benchdb")
	if err == nil {
		t.Fatal("a DSN of another database was accepted")
	}
	if strings.Contains(err.Error(), "s3cret") {
		t.Errorf("the error repeats the password: %v", err)
	}
}
