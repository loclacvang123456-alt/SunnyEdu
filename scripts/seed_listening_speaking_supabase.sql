-- Chạy trực tiếp trong Supabase SQL Editor để tạo sẵn đề mẫu 4 câu (2 Listening + 2 Speaking)
-- và tự động giao cho toàn bộ học sinh đang ACTIVE.
-- An toàn khi chạy lại nhiều lần (idempotent).

DO $$
DECLARE
    v_owner_id      uuid;
    v_exam_id       uuid := '11111111-1111-4111-8111-111111111001';
    v_version_id    uuid := '11111111-1111-4111-8111-111111111002';
    v_assignment_id uuid := '11111111-1111-4111-8111-111111111003';

    v_p_l1 uuid := '11111111-1111-4111-8111-111111111011';
    v_p_l2 uuid := '11111111-1111-4111-8111-111111111012';
    v_p_s1 uuid := '11111111-1111-4111-8111-111111111013';
    v_p_s2 uuid := '11111111-1111-4111-8111-111111111014';

    v_q1 uuid := '11111111-1111-4111-8111-111111111021';
    v_q2 uuid := '11111111-1111-4111-8111-111111111022';
    v_q3 uuid := '11111111-1111-4111-8111-111111111023';
    v_q4 uuid := '11111111-1111-4111-8111-111111111024';

    v_q1_a uuid := '11111111-1111-4111-8111-111111111101';
    v_q1_b uuid := '11111111-1111-4111-8111-111111111102';
    v_q1_c uuid := '11111111-1111-4111-8111-111111111103';
    v_q1_d uuid := '11111111-1111-4111-8111-111111111104';

    v_q2_a uuid := '11111111-1111-4111-8111-111111111201';
    v_q2_b uuid := '11111111-1111-4111-8111-111111111202';
    v_q2_c uuid := '11111111-1111-4111-8111-111111111203';
    v_q2_d uuid := '11111111-1111-4111-8111-111111111204';

    v_q3_a uuid := '11111111-1111-4111-8111-111111111301';
    v_q4_a uuid := '11111111-1111-4111-8111-111111111401';
BEGIN
    -- 1. Lấy tài khoản giáo viên (OWNER) đầu tiên
    SELECT id INTO v_owner_id
    FROM accounts_user
    WHERE role = 'OWNER'
    ORDER BY created_at ASC
    LIMIT 1;

    IF v_owner_id IS NULL THEN
        RAISE EXCEPTION 'Không tìm thấy tài khoản OWNER trong bảng accounts_user.';
    END IF;

    -- 2. Tạo Exam & ExamVersion (PUBLISHED)
    INSERT INTO content_exam (id, created_at, updated_at, title, created_by_id, archived_at)
    VALUES (v_exam_id, NOW(), NOW(), 'Bài test Nghe & Nói (Listening & Speaking Demo)', v_owner_id, NULL)
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO content_examversion (id, created_at, updated_at, exam_id, number, status, revision, published_at)
    VALUES (v_version_id, NOW(), NOW(), v_exam_id, 1, 'PUBLISHED', 0, NOW())
    ON CONFLICT (id) DO NOTHING;

    -- 3. Tạo 4 Passages (chứa transcript; Render sẽ tự tạo & cache MP3 bằng edge-tts khi học sinh bấm nghe)
    INSERT INTO content_passage (id, created_at, updated_at, version_id, ref, text_body, audio_asset_id, transcript)
    VALUES
        (v_p_l1, NOW(), NOW(), v_version_id, 'L1', '', NULL, 'Hello! My name is Lucy. I am eight years old and I have a cute brown dog.'),
        (v_p_l2, NOW(), NOW(), v_version_id, 'L2', '', NULL, 'Every Sunday morning, Tom goes to the park with his father to ride his bike.'),
        (v_p_s1, NOW(), NOW(), v_version_id, 'S1', '', NULL, 'Hello, my name is Tom. I like reading books.'),
        (v_p_s2, NOW(), NOW(), v_version_id, 'S2', '', NULL, 'The weather is sunny and warm today.')
    ON CONFLICT (id) DO NOTHING;

    -- 4. Tạo 4 Questions (2 Listening + 2 Speaking, mỗi câu 2.5 điểm = 10 điểm)
    INSERT INTO content_question (id, created_at, updated_at, version_id, position, type, skill, difficulty, prompt, max_points, passage_id, explanation, image_url, pirate_game)
    VALUES
        (v_q1, NOW(), NOW(), v_version_id, 1, 'SINGLE_CHOICE', 'LISTENING', 'FOUNDATION',
         'Nghe đoạn âm thanh và chọn con vật bạn Lucy nuôi:', 2.50, v_p_l1,
         'Trong bài nghe: "I have a cute brown dog." (Bạn Lucy nuôi một chú chó màu nâu).', '', NULL),
        (v_q2, NOW(), NOW(), v_version_id, 2, 'SINGLE_CHOICE', 'LISTENING', 'FOUNDATION',
         'Nghe đoạn âm thanh và chọn hoạt động Tom làm vào sáng Chủ nhật:', 2.50, v_p_l2,
         'Trong bài nghe: "Tom goes to the park with his father to ride his bike."', '', NULL),
        (v_q3, NOW(), NOW(), v_version_id, 3, 'AUDIO', 'SPEAKING', 'FOUNDATION',
         'Nghe mẫu rồi bấm micro đọc to câu tiếng Anh sau:', 2.50, v_p_s1,
         'Chú ý phát âm rõ âm cuối /s/ trong từ "books" và đọc tự nhiên.', '', NULL),
        (v_q4, NOW(), NOW(), v_version_id, 4, 'AUDIO', 'SPEAKING', 'FOUNDATION',
         'Nghe mẫu rồi bấm micro đọc to câu tiếng Anh sau:', 2.50, v_p_s2,
         'Chú ý âm "th" trong từ "weather" và từ "warm".', '', NULL)
    ON CONFLICT (id) DO NOTHING;

    -- 5. Tạo Options & Đáp án đúng cho 2 câu Listening + Câu mẫu cho 2 câu Speaking
    INSERT INTO content_questionoption (id, created_at, updated_at, question_id, key, position, content)
    VALUES
        (v_q1_a, NOW(), NOW(), v_q1, 'A', 1, 'A brown dog'),
        (v_q1_b, NOW(), NOW(), v_q1, 'B', 2, 'A white cat'),
        (v_q1_c, NOW(), NOW(), v_q1, 'C', 3, 'A green bird'),
        (v_q1_d, NOW(), NOW(), v_q1, 'D', 4, 'A small fish'),

        (v_q2_a, NOW(), NOW(), v_q2, 'A', 1, 'Ride his bike in the park'),
        (v_q2_b, NOW(), NOW(), v_q2, 'B', 2, 'Swim at the beach'),
        (v_q2_c, NOW(), NOW(), v_q2, 'C', 3, 'Play football at school'),
        (v_q2_d, NOW(), NOW(), v_q2, 'D', 4, 'Read books at the library'),

        (v_q3_a, NOW(), NOW(), v_q3, 'A', 1, 'Hello, my name is Tom. I like reading books.'),
        (v_q4_a, NOW(), NOW(), v_q4, 'A', 1, 'The weather is sunny and warm today.')
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO content_answerkeyoption (id, created_at, updated_at, question_id, option_id)
    VALUES
        ('11111111-1111-4111-8111-111111111501', NOW(), NOW(), v_q1, v_q1_a),
        ('11111111-1111-4111-8111-111111111502', NOW(), NOW(), v_q2, v_q2_a)
    ON CONFLICT (id) DO NOTHING;

    -- 6. Tạo 4 Rubric Criteria cho mỗi câu Speaking
    INSERT INTO content_rubriccriterion (id, created_at, updated_at, question_id, key, position, label, level_descriptions)
    VALUES
        ('11111111-1111-4111-8111-111111111601', NOW(), NOW(), v_q3, 'pronunciation', 1, 'Phát âm', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb),
        ('11111111-1111-4111-8111-111111111602', NOW(), NOW(), v_q3, 'fluency',       2, 'Độ trôi chảy', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb),
        ('11111111-1111-4111-8111-111111111603', NOW(), NOW(), v_q3, 'completeness',  3, 'Độ đầy đủ', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb),
        ('11111111-1111-4111-8111-111111111604', NOW(), NOW(), v_q3, 'intonation',    4, 'Ngữ điệu', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb),

        ('11111111-1111-4111-8111-111111111701', NOW(), NOW(), v_q4, 'pronunciation', 1, 'Phát âm', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb),
        ('11111111-1111-4111-8111-111111111702', NOW(), NOW(), v_q4, 'fluency',       2, 'Độ trôi chảy', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb),
        ('11111111-1111-4111-8111-111111111703', NOW(), NOW(), v_q4, 'completeness',  3, 'Độ đầy đủ', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb),
        ('11111111-1111-4111-8111-111111111704', NOW(), NOW(), v_q4, 'intonation',    4, 'Ngữ điệu', '{"0":"Chưa đạt","1":"Đạt"}'::jsonb)
    ON CONFLICT (id) DO NOTHING;

    -- 7. Tạo Assignment (PUBLISHED, mở ngay, hạn 30 ngày)
    INSERT INTO assignments_assignment (
        id, version_id, title, code, mode, game_feedback_enabled, instant_feedback,
        time_limit_minutes, status, opens_at, due_at, late_until, late_policy,
        revision, published_at, answers_released_at, cancel_reason, created_at, updated_at
    )
    VALUES (
        v_assignment_id, v_version_id, 'Bài test Nghe & Nói (Listening & Speaking Demo)', 'LS-DEMO1',
        'PRACTICE', FALSE, TRUE, 30, 'PUBLISHED',
        NOW() - INTERVAL '5 minutes', NOW() + INTERVAL '30 days', NOW() + INTERVAL '30 days', 'ALLOW',
        0, NOW(), NULL, '', NOW(), NOW()
    )
    ON CONFLICT (id) DO NOTHING;

    -- 8. Giao bài cho toàn bộ học sinh đang ACTIVE
    INSERT INTO assignments_assignmentrecipient (
        id, assignment_id, student_id, state, assigned_at, due_at_override,
        max_attempts, exempt_reason, school_class_id, school_id, grade,
        school_year, school_name_snapshot, school_class_name_snapshot, current_attempt_id
    )
    SELECT
        gen_random_uuid(), v_assignment_id, u.id, 'ASSIGNED', NOW(), NULL,
        5, '', NULL, NULL, NULL,
        '', '', '', NULL
    FROM accounts_user u
    WHERE u.role = 'STUDENT' AND u.status = 'ACTIVE'
    ON CONFLICT (assignment_id, student_id) DO NOTHING;
END $$;
