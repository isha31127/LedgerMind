-- LM-24: Seed base RBAC roles, permission codes, and role-permission mappings.
-- Preserves existing users by assigning the default USER role where missing.

INSERT INTO roles (name, description)
VALUES
    ('USER', 'Standard authenticated user managing their own financial resources.'),
    ('ADMIN', 'Platform administrator authorized for user/role administration and restricted logs.')
ON CONFLICT (name) DO NOTHING;

INSERT INTO permissions (name, resource, action, description)
VALUES
    ('account:create', 'account', 'create', 'Create financial accounts for the authenticated user.'),
    ('account:read', 'account', 'read', 'Read financial accounts owned by the authenticated user.'),
    ('account:update', 'account', 'update', 'Update financial accounts owned by the authenticated user.'),
    ('account:delete', 'account', 'delete', 'Delete financial accounts owned by the authenticated user.'),
    ('transaction:create', 'transaction', 'create', 'Create transactions owned by the authenticated user.'),
    ('transaction:read', 'transaction', 'read', 'Read transactions owned by the authenticated user.'),
    ('transaction:update', 'transaction', 'update', 'Update transactions owned by the authenticated user.'),
    ('transaction:delete', 'transaction', 'delete', 'Delete transactions owned by the authenticated user.'),
    ('budget:create', 'budget', 'create', 'Create budgets owned by the authenticated user.'),
    ('budget:read', 'budget', 'read', 'Read budgets and spending analysis owned by the authenticated user.'),
    ('budget:update', 'budget', 'update', 'Update budgets owned by the authenticated user.'),
    ('budget:delete', 'budget', 'delete', 'Delete budgets owned by the authenticated user.'),
    ('goal:create', 'goal', 'create', 'Create financial goals and contributions owned by the authenticated user.'),
    ('goal:read', 'goal', 'read', 'Read financial goals and contributions owned by the authenticated user.'),
    ('goal:update', 'goal', 'update', 'Update financial goals owned by the authenticated user.'),
    ('goal:delete', 'goal', 'delete', 'Delete financial goals owned by the authenticated user.'),
    ('category:manage', 'category', 'manage', 'Create, read, update, and delete custom categories.'),
    ('statement:upload', 'statement', 'upload', 'Upload and validate bank statement files.'),
    ('statement:read', 'statement', 'read', 'Read statement upload metadata owned by the authenticated user.'),
    ('statement:update', 'statement', 'update', 'Update statement upload statuses owned by the authenticated user.'),
    ('investment:research', 'investment', 'research', 'Create and read user-owned investment research notes.'),
    ('advisor:chat', 'advisor', 'chat', 'Interact with user-scoped financial advisor sessions.'),
    ('advisor:insight:read', 'advisor', 'insight:read', 'Read financial insights generated for the authenticated user.'),
    ('user:read', 'user', 'read', 'Read user profile or administrative user listings when authorized.'),
    ('user:update', 'user', 'update', 'Update user profile details.'),
    ('user:manage', 'user', 'manage', 'Perform administrative user management operations.'),
    ('role:manage', 'role', 'manage', 'Assign or revoke RBAC roles for users.'),
    ('logs:read', 'logs', 'read', 'Read restricted operational logs.')
ON CONFLICT (name) DO NOTHING;

-- USER role: full access to user-owned financial operations, no admin privileges.
INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles AS r
CROSS JOIN permissions AS p
WHERE r.name = 'USER'
  AND p.name IN (
      'account:create',
      'account:read',
      'account:update',
      'account:delete',
      'transaction:create',
      'transaction:read',
      'transaction:update',
      'transaction:delete',
      'budget:create',
      'budget:read',
      'budget:update',
      'budget:delete',
      'goal:create',
      'goal:read',
      'goal:update',
      'goal:delete',
      'category:manage',
      'statement:upload',
      'statement:read',
      'statement:update',
      'investment:research',
      'advisor:chat',
      'advisor:insight:read',
      'user:read',
      'user:update'
  )
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- ADMIN role: administrative permissions only; does not grant unrestricted access to user financial data.
INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles AS r
CROSS JOIN permissions AS p
WHERE r.name = 'ADMIN'
  AND p.name IN (
      'user:read',
      'user:update',
      'user:manage',
      'role:manage',
      'logs:read'
  )
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Backfill existing users with the default USER role idempotently.
INSERT INTO user_roles (user_id, role_id)
SELECT u.id, r.id
FROM users AS u
CROSS JOIN roles AS r
WHERE r.name = 'USER'
  AND NOT EXISTS (
      SELECT 1
      FROM user_roles AS ur
      WHERE ur.user_id = u.id
        AND ur.role_id = r.id
  )
ON CONFLICT (user_id, role_id) DO NOTHING;
