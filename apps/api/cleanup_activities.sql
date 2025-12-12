-- Cleanup duplicate Activity records, keeping only the most recent one per (messageId, type)

-- Step 1: Find duplicates
SELECT messageId, type, COUNT(*) as count 
FROM activity 
GROUP BY messageId, type 
HAVING COUNT(*) > 1;

-- Step 2: Delete duplicates, keeping only the most recent (highest createdAt)
DELETE FROM activity a1
USING activity a2
WHERE a1.id < a2.id 
  AND a1."messageId" = a2."messageId" 
  AND a1.type = a2.type;

-- Step 3: Verify no duplicates remain
SELECT messageId, type, COUNT(*) as count 
FROM activity 
GROUP BY messageId, type 
HAVING COUNT(*) > 1;
