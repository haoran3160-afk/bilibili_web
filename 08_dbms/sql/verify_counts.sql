USE bilibili_dbms;

SELECT 'users' AS table_name, COUNT(*) AS row_count FROM users
UNION ALL SELECT 'uploaders', COUNT(*) FROM uploaders
UNION ALL SELECT 'categories', COUNT(*) FROM categories
UNION ALL SELECT 'videos', COUNT(*) FROM videos
UNION ALL SELECT 'weeks', COUNT(*) FROM weeks
UNION ALL SELECT 'weekly_rankings', COUNT(*) FROM weekly_rankings
UNION ALL SELECT 'video_statistics', COUNT(*) FROM video_statistics
UNION ALL SELECT 'tags', COUNT(*) FROM tags
UNION ALL SELECT 'video_tags', COUNT(*) FROM video_tags
UNION ALL SELECT 'favorites', COUNT(*) FROM favorites
UNION ALL SELECT 'comments', COUNT(*) FROM comments
UNION ALL SELECT 'admin_logs', COUNT(*) FROM admin_logs;
