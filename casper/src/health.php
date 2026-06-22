<?php
header('Content-Type: application/json');
echo json_encode(["status" => "ok", "service" => "casper", "version" => "1.0.0"]);