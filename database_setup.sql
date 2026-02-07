-- =============================================
-- Database-Centric Security Event Monitoring System
-- Database Setup Script
-- =============================================

USE SecurityMonitoring;
GO

-- =============================================
-- 1. Add role column to users table (if not exists)
-- =============================================
IF NOT EXISTS (
    SELECT * FROM INFORMATION_SCHEMA.COLUMNS 
    WHERE TABLE_NAME = 'users' AND COLUMN_NAME = 'role'
)
BEGIN
    ALTER TABLE users ADD role VARCHAR(20) DEFAULT 'user';
    PRINT 'Role column added to users table';
END
ELSE
BEGIN
    PRINT 'Role column already exists';
END
GO

-- =============================================
-- 2. Set admin user role (update existing admin user)
-- =============================================
UPDATE users 
SET role = 'admin' 
WHERE username = 'admin';
GO

-- =============================================
-- 3. Create access_requests table
-- =============================================
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'access_requests')
BEGIN
    CREATE TABLE access_requests (
        req_id INT PRIMARY KEY IDENTITY(1,1),
        user_id INT NOT NULL,
        reason NVARCHAR(500) NOT NULL,
        req_time DATETIME DEFAULT GETDATE(),
        status VARCHAR(20) DEFAULT 'pending',
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    );
    PRINT 'access_requests table created successfully';
END
ELSE
BEGIN
    PRINT 'access_requests table already exists';
END
GO

-- =============================================
-- 4. Create indexes for better performance
-- =============================================
IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name = 'IX_access_requests_user_id')
BEGIN
    CREATE INDEX IX_access_requests_user_id ON access_requests(user_id);
    PRINT 'Index IX_access_requests_user_id created';
END
GO

IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name = 'IX_access_requests_status')
BEGIN
    CREATE INDEX IX_access_requests_status ON access_requests(status);
    PRINT 'Index IX_access_requests_status created';
END
GO

-- =============================================
-- 5. Ensure existing tables exist (if not, create them)
-- =============================================

-- Users table (if not exists)
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'users')
BEGIN
    CREATE TABLE users (
        user_id INT PRIMARY KEY IDENTITY(1,1),
        username VARCHAR(50) UNIQUE NOT NULL,
        password VARCHAR(255) NOT NULL,
        role VARCHAR(20) DEFAULT 'user',
        is_blocked BIT DEFAULT 0,
        created_at DATETIME DEFAULT GETDATE()
    );
    PRINT 'users table created';
END
GO

-- Events table (if not exists)
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'events')
BEGIN
    CREATE TABLE events (
        event_id INT PRIMARY KEY IDENTITY(1,1),
        user_id INT NOT NULL,
        system_id INT NOT NULL,
        event_type VARCHAR(50) NOT NULL,
        event_time DATETIME DEFAULT GETDATE(),
        status VARCHAR(20) NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    );
    PRINT 'events table created';
END
GO

-- Alerts table (if not exists)
IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'alerts')
BEGIN
    CREATE TABLE alerts (
        alert_id INT PRIMARY KEY IDENTITY(1,1),
        user_id INT NOT NULL,
        alert_message NVARCHAR(500) NOT NULL,
        alert_time DATETIME DEFAULT GETDATE(),
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    );
    PRINT 'alerts table created';
END
GO

-- =============================================
-- 6. Create or update stored procedures for attack detection
-- =============================================

-- Stored procedure to detect failed login attacks
IF EXISTS (SELECT * FROM sys.objects WHERE type = 'P' AND name = 'sp_DetectFailedLoginAttack')
    DROP PROCEDURE sp_DetectFailedLoginAttack;
GO

CREATE PROCEDURE sp_DetectFailedLoginAttack
    @UserID INT,
    @Threshold INT = 3
AS
BEGIN
    SET NOCOUNT ON;
    
    DECLARE @FailedCount INT;
    
    -- Count failed login attempts in last 5 minutes
    SELECT @FailedCount = COUNT(*)
    FROM events
    WHERE user_id = @UserID
      AND event_type = 'login'
      AND status = 'failed'
      AND event_time >= DATEADD(MINUTE, -5, GETDATE());
    
    -- If threshold exceeded, block user and create alert
    IF @FailedCount >= @Threshold
    BEGIN
        -- Block the user
        UPDATE users
        SET is_blocked = 1
        WHERE user_id = @UserID;
        
        -- Create alert
        INSERT INTO alerts (user_id, alert_message, alert_time)
        VALUES (@UserID, 
                'User blocked due to ' + CAST(@FailedCount AS VARCHAR) + ' failed login attempts in 5 minutes',
                GETDATE());
        
        SELECT 1 AS AttackDetected, @FailedCount AS FailedAttempts;
    END
    ELSE
    BEGIN
        SELECT 0 AS AttackDetected, @FailedCount AS FailedAttempts;
    END
END
GO

PRINT 'Stored procedure sp_DetectFailedLoginAttack created';
GO

-- =============================================
-- 7. Create trigger for automatic attack detection
-- =============================================

-- Drop trigger if exists
IF EXISTS (SELECT * FROM sys.objects WHERE type = 'TR' AND name = 'trg_DetectLoginAttack')
    DROP TRIGGER trg_DetectLoginAttack;
GO

CREATE TRIGGER trg_DetectLoginAttack
ON events
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;
    
    DECLARE @UserID INT;
    DECLARE @EventType VARCHAR(50);
    DECLARE @Status VARCHAR(20);
    
    -- Get the inserted event details
    SELECT @UserID = user_id, @EventType = event_type, @Status = status
    FROM inserted;
    
    -- If it's a failed login, check for attack
    IF @EventType = 'login' AND @Status = 'failed'
    BEGIN
        EXEC sp_DetectFailedLoginAttack @UserID, 3;
    END
END
GO

PRINT 'Trigger trg_DetectLoginAttack created';
GO

-- =============================================
-- 8. Create view for failed login summary
-- =============================================

IF EXISTS (SELECT * FROM sys.views WHERE name = 'failed_summary')
    DROP VIEW failed_summary;
GO

CREATE VIEW failed_summary
AS
SELECT 
    u.username,
    COUNT(e.event_id) AS failed_attempts,
    MAX(e.event_time) AS last_failed_attempt,
    MIN(e.event_time) AS first_failed_attempt
FROM users u
INNER JOIN events e ON u.user_id = e.user_id
WHERE e.event_type = 'login' AND e.status = 'failed'
GROUP BY u.username;
GO

PRINT 'View failed_summary created';
GO

-- =============================================
-- 9. Sample data (optional - for testing)
-- =============================================

-- Create admin user if doesn't exist (password will be hashed by Python app)
-- Note: This creates a user with plaintext password 'admin123' which will be migrated to bcrypt on first login
IF NOT EXISTS (SELECT * FROM users WHERE username = 'admin')
BEGIN
    INSERT INTO users (username, password, role, is_blocked)
    VALUES ('admin', 'admin123', 'admin', 0);
    PRINT 'Admin user created (password: admin123 - will be hashed on first login)';
END
GO

-- =============================================
-- 10. Grant permissions (adjust as needed)
-- =============================================

-- Ensure proper permissions are set
-- This assumes you're using Windows Authentication
-- Adjust if using SQL Server Authentication

PRINT 'Database setup completed successfully!';
PRINT '';
PRINT 'Next steps:';
PRINT '1. Run the Python application (security_app.py)';
PRINT '2. Login with admin account';
PRINT '3. Create new users through the UI';
PRINT '4. All passwords will be automatically hashed with bcrypt';
PRINT '';
PRINT 'Note: Existing plaintext passwords will be migrated to bcrypt on first login';
