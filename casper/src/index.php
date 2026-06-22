<?php
/**
 * casper — Interface mínima para o serviço de resposta (área da saúde)
 *
 * Aceita JSON via POST (Content-Type: application/json) ou
 * via formulário com campo "json_data".
 */

$rawJson = null;
$error   = null;

// ─── Receber JSON ───
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $contentType = $_SERVER['CONTENT_TYPE'] ?? '';

    if (stripos($contentType, 'application/json') !== false) {
        $rawJson = file_get_contents('php://input');
    } elseif (isset($_POST['json_data'])) {
        $rawJson = $_POST['json_data'];
    }
}

// ─── Parse ───
$data = null;
if ($rawJson !== null) {
    $data = json_decode($rawJson, true);
    if (json_last_error() !== JSON_ERROR_NONE) {
        $error = 'JSON inválido: ' . json_last_error_msg();
        $data  = null;
    }
}

// ─── Se não há dados, mostra formulário de entrada ───
if ($data === null) {
    renderLanding($error);
    exit;
}

// ─── Renderiza a resposta ───
renderResponse($data);

/* ═══════════════════════════════════════════════════
   FUNÇÕES
   ═══════════════════════════════════════════════════ */

function renderLanding(?string $error): void
{
?>
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>casper</title>
    <link rel="stylesheet" href="assets/style.css">
</head>
<body>
    <div class="casper">
        <div class="form-container">
            <div class="header-left">
                <div class="header-icon" style="background:var(--accent-bg);border:1px solid rgba(59,130,246,0.2);color:var(--accent);">
                    <span>&#9670;</span>
                </div>
                <div>
                    <div class="header-title">casper</div>
                    <div class="header-meta">interface de resposta</div>
                </div>
            </div>

            <?php if ($error): ?>
                <div class="error-box"><?= htmlspecialchars($error) ?></div>
            <?php endif; ?>

            <div class="form-card">
                <h2>Enviar resposta</h2>
                <p>Cole o JSON retornado pelo serviço <strong>resposta</strong> abaixo.</p>
                <form method="POST">
                    <textarea name="json_data" placeholder='{"service":"resposta","severity":"critical",...}'></textarea>
                    <button type="submit">Renderizar</button>
                </form>
            </div>

            <div class="form-footer">
                aceita POST com Content-Type: application/json ou formulário
            </div>
        </div>
    </div>
</body>
</html>
<?php
}

function renderResponse(array $data): void
{
    $patientId  = $data['patient_id']  ?? '—';
    $evaluatedAt = $data['evaluated_at'] ?? '';
    $severity   = $data['severity']    ?? 'info';
    $narrative  = $data['narrative']   ?? [];
    $dashboard  = $data['dashboard']   ?? [];
    $alerts     = $data['alerts']      ?? [];
    $recs       = $data['recommendations'] ?? [];
    $immActions = $data['immediate_actions'] ?? [];

    // Formata data
    $formattedDate = '';
    if ($evaluatedAt) {
        $dt = new DateTime($evaluatedAt);
        $formattedDate = $dt->format('d/m/Y H:i');
    }

    $severityLabel = $dashboard['overall_severity_label'] ?? ucfirst($severity);
?>
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>casper — <?= htmlspecialchars($patientId) ?></title>
    <link rel="stylesheet" href="assets/style.css">
</head>
<body>
<div class="casper">

    <!-- ═══ Header ═══ -->
    <div class="header">
        <div class="header-left">
            <div class="header-icon <?= htmlspecialchars($severity) ?>">
                <span>&#9888;</span>
            </div>
            <div>
                <div class="header-title">Paciente <?= htmlspecialchars($patientId) ?></div>
                <div class="header-meta">Avaliado em <?= htmlspecialchars($formattedDate) ?></div>
            </div>
        </div>
        <div class="severity-badge <?= htmlspecialchars($severity) ?>">
            <span class="dot"></span>
            <?= htmlspecialchars($severityLabel) ?>
        </div>
    </div>

    <!-- ═══ Primary Alert ═══ -->
    <?php
    $primaryAlert = null;
    foreach ($alerts['critical'] ?? [] as $a) {
        $primaryAlert = $a;
        break;
    }
    if ($primaryAlert):
    ?>
    <div class="section">
        <div class="section-label">Alerta Principal</div>
        <div class="primary-alert">
            <span class="alert-icon">&#9888;</span>
            <div class="alert-body">
                <div class="alert-title">Emergência Hipertensiva</div>
                <div class="alert-message"><?= htmlspecialchars($primaryAlert['message'] ?? '') ?></div>
            </div>
        </div>
    </div>
    <?php endif; ?>

    <!-- ═══ Narrative ═══ -->
    <?php if (!empty($narrative)): ?>
    <div class="section">
        <div class="section-label">Resumo Clínico</div>
        <div class="narrative">
            <div class="narrative-title"><?= htmlspecialchars($narrative['headline'] ?? '') ?></div>
            <div class="narrative-body"><?= htmlspecialchars($narrative['body'] ?? '') ?></div>
            <?php if (!empty($narrative['severity_text'])): ?>
                <div class="narrative-severity"><?= htmlspecialchars($narrative['severity_text']) ?></div>
            <?php endif; ?>
        </div>
    </div>
    <?php endif; ?>

    <!-- ═══ Conditions ═══ -->
    <?php if (!empty($narrative['conditions'])): ?>
    <div class="section">
        <div class="section-label">Condições Identificadas</div>
        <div class="conditions-grid">
            <?php foreach ($narrative['conditions'] as $cond): ?>
                <span class="condition-chip"><?= htmlspecialchars($cond) ?></span>
            <?php endforeach; ?>
        </div>
    </div>
    <?php endif; ?>

    <!-- ═══ Metrics ═══ -->
    <div class="section">
        <div class="section-label">Métricas</div>
        <div class="metrics-row">
            <div class="metric-card">
                <div class="metric-value text-muted"><?= (int)($dashboard['total_rules_evaluated'] ?? 0) ?></div>
                <div class="metric-label">Regras Avaliadas</div>
            </div>
            <div class="metric-card">
                <div class="metric-value text-critical"><?= (int)($dashboard['total_rules_triggered'] ?? 0) ?></div>
                <div class="metric-label">Regras Acionadas</div>
            </div>
            <div class="metric-card">
                <div class="metric-value text-critical"><?= htmlspecialchars($dashboard['trigger_rate'] ?? '0%') ?></div>
                <div class="metric-label">Taxa de Acionamento</div>
            </div>
        </div>
    </div>

    <div class="divider"></div>

    <!-- ═══ Immediate Actions ═══ -->
    <?php if (!empty($immActions)): ?>
    <div class="section">
        <div class="section-label">Ações Imediatas</div>
        <div class="actions-list">
            <?php foreach ($immActions as $act):
                $p = $act['priority'] ?? 3;
                $pClass = $p <= 1 ? 'p1' : ($p <= 2 ? 'p2' : 'p3');
            ?>
            <div class="action-item">
                <div class="action-priority <?= $pClass ?>"><?= $p ?></div>
                <div class="action-content">
                    <div class="action-text"><?= htmlspecialchars($act['action'] ?? '') ?></div>
                    <div class="action-detail">
                        <span class="action-tag category"><?= htmlspecialchars($act['rule'] ?? '') ?></span>
                        <?php if (!empty($act['timeframe'])): ?>
                            <span class="action-tag timeframe"><?= htmlspecialchars($act['timeframe']) ?></span>
                        <?php endif; ?>
                    </div>
                </div>
            </div>
            <?php endforeach; ?>
        </div>
    </div>
    <?php endif; ?>

    <!-- ═══ High Alerts ═══ -->
    <?php if (!empty($alerts['high'])): ?>
    <div class="section">
        <div class="section-label">Alertas — Alto Risco</div>
        <div class="alert-list">
            <?php foreach ($alerts['high'] as $a): ?>
            <div class="alert-item">
                <div class="severity-indicator high"></div>
                <div class="alert-content">
                    <div class="alert-msg"><?= htmlspecialchars($a['message'] ?? '') ?></div>
                    <div class="alert-meta">
                        <span class="alert-category"><?= htmlspecialchars($a['category'] ?? '') ?></span>
                        <span class="alert-rule"><?= htmlspecialchars($a['rule'] ?? '') ?></span>
                    </div>
                </div>
            </div>
            <?php endforeach; ?>
        </div>
    </div>
    <?php endif; ?>

    <!-- ═══ Medium Alerts ═══ -->
    <?php if (!empty($alerts['medium'])): ?>
    <div class="section">
        <div class="section-label">Alertas — Moderado</div>
        <div class="alert-list">
            <?php foreach ($alerts['medium'] as $a): ?>
            <div class="alert-item">
                <div class="severity-indicator medium"></div>
                <div class="alert-content">
                    <div class="alert-msg"><?= htmlspecialchars($a['message'] ?? '') ?></div>
                    <div class="alert-meta">
                        <span class="alert-category"><?= htmlspecialchars($a['category'] ?? '') ?></span>
                        <span class="alert-rule"><?= htmlspecialchars($a['rule'] ?? '') ?></span>
                    </div>
                </div>
            </div>
            <?php endforeach; ?>
        </div>
    </div>
    <?php endif; ?>

    <div class="divider"></div>

    <!-- ═══ Recommendations ═══ -->
    <?php if (!empty($recs)): ?>
    <div class="section">
        <div class="section-label">Recomendações</div>
        <div class="actions-list">
            <?php foreach ($recs as $rec):
                $p = $rec['priority'] ?? 3;
                $pClass = $p <= 1 ? 'p1' : ($p <= 2 ? 'p2' : 'p3');
            ?>
            <div class="action-item">
                <div class="action-priority <?= $pClass ?>"><?= $p ?></div>
                <div class="action-content">
                    <div class="action-text"><?= htmlspecialchars($rec['message'] ?? '') ?></div>
                    <div class="action-detail">
                        <span class="action-tag category"><?= htmlspecialchars($rec['category'] ?? '') ?></span>
                        <?php if (!empty($rec['timeframe'])): ?>
                            <span class="action-tag timeframe"><?= htmlspecialchars($rec['timeframe']) ?></span>
                        <?php endif; ?>
                    </div>
                </div>
            </div>
            <?php endforeach; ?>
        </div>
    </div>
    <?php endif; ?>

    <!-- ═══ Footer ═══ -->
    <div class="footer">
        <div class="footer-text">casper v1.0.0</div>
        <div class="footer-text"><?= htmlspecialchars($data['generated_at'] ?? '') ?></div>
    </div>

</div>
</body>
</html>
<?php
}