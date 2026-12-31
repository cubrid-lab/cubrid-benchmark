package bench

import (
	"database/sql"
	"fmt"
	"os"
	"testing"

	_ "github.com/cubrid-lab/cubrid-go"
)

func envOrDefault(key string, defaultValue string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return defaultValue
}

func getCubridDSN() string {
	host := envOrDefault("CUBRID_HOST", "localhost")
	port := envOrDefault("CUBRID_PORT", "33000")
	database := envOrDefault("CUBRID_DB", "benchdb")
	return fmt.Sprintf("cubrid://dba:@%s:%s/%s", host, port, database)
}

func openCubrid(t testing.TB) *sql.DB {
	t.Helper()
	db, err := sql.Open("cubrid", getCubridDSN())
	if err != nil {
		t.Fatalf("open cubrid: %v", err)
	}
	if err = db.Ping(); err != nil {
		db.Close()
		t.Fatalf("ping cubrid: %v", err)
	}
	return db
}
