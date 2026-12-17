def runPlatformCmd(String unixCmd, String winCmd) {
    if (isUnix()) {
        sh unixCmd
    } else {
        bat winCmd
    }
}

pipeline {
    agent any

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '10'))
        disableConcurrentBuilds()
    }

    triggers {
        githubPush()
    }

    parameters {
        choice(
            name: 'DEPLOY_TARGET',
            choices: ['docker-compose', 'kubernetes', 'helm'],
            description: 'Target runtime environment for automated deployment (Task 7)'
        )
        choice(
            name: 'APP_ENV',
            choices: ['staging', 'production'],
            description: 'Target deployment environment'
        )
    }

    environment {
        APP_VERSION = "1.0.${BUILD_NUMBER}"
        BACKEND_IMAGE = "freshmart-backend"
        FRONTEND_IMAGE = "freshmart-frontend"
        FRONTEND_PORT = "8088"
        K8S_NAMESPACE = "freshmart"
        DOCKER_BUILDKIT = "1"
    }

    stages {
        // Task 3: Declarative Jenkins Pipeline - Checkout & Build Stage
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build Docker Images') {
            steps {
                echo "Building FreshMart Docker images version ${APP_VERSION}..."
                script {
                    runPlatformCmd(
                        """
                        docker build -t ${BACKEND_IMAGE}:${APP_VERSION} -t ${BACKEND_IMAGE}:latest ./backend
                        docker build -t ${FRONTEND_IMAGE}:${APP_VERSION} -t ${FRONTEND_IMAGE}:latest ./frontend
                        """,
                        """
                        docker build -t %BACKEND_IMAGE%:%APP_VERSION% -t %BACKEND_IMAGE%:latest ./backend && ^
                        docker build -t %FRONTEND_IMAGE%:%APP_VERSION% -t %FRONTEND_IMAGE%:latest ./frontend
                        """
                    )
                }
            }
        }

        // Task 4: Automate Unit and Integration Tests
        stage('Unit Tests') {
            steps {
                echo "Running unit tests inside backend container..."
                script {
                    runPlatformCmd(
                        """
                        docker run --rm --user root \
                            -v "\$(pwd)/backend:/app" \
                            -w /app \
                            ${BACKEND_IMAGE}:${APP_VERSION} \
                            sh -c "pip install --no-cache-dir -q -r requirements-dev.txt && pytest tests/unit -v --junitxml=/app/junit-unit.xml"
                        """,
                        """
                        docker run --rm --user root -v "%WORKSPACE%\\backend:/app" -w /app %BACKEND_IMAGE%:%APP_VERSION% sh -c "pip install --no-cache-dir -q -r requirements-dev.txt && pytest tests/unit -v --junitxml=/app/junit-unit.xml"
                        """
                    )
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'backend/junit-unit.xml'
                }
            }
        }

        stage('Integration Tests (PostgreSQL)') {
            steps {
                echo "Running API integration tests against PostgreSQL..."
                script {
                    def cmd = "docker compose -f docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from integration-tests"
                    runPlatformCmd(cmd, cmd)
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'backend/junit-results.xml'
                    script {
                        runPlatformCmd(
                            'docker compose -f docker-compose.test.yml down -v || true',
                            'docker compose -f docker-compose.test.yml down -v || exit /b 0'
                        )
                    }
                }
            }
        }

        // Task 5: Integrate Static Application Security Testing (SAST)
        stage('SAST Security Scan') {
            steps {
                echo "Running Bandit (Python SAST), Semgrep, and Trivy vulnerability scans..."
                script {
                    runPlatformCmd(
                        """
                        docker run --rm -v "\$(pwd):/src" -w /src python:3.13-slim sh -c \
                            "pip install --no-cache-dir -q bandit && bandit -c .bandit -r backend/app -f json -o bandit-report.json && bandit -c .bandit -r backend/app"
                        docker run --rm -v "\$(pwd):/src" semgrep/semgrep:latest \
                            semgrep --config p/python --config p/javascript --error --json --output /src/semgrep-report.json /src/backend/app /src/frontend
                        docker run --rm -v "\$(pwd):/src" \
                            aquasec/trivy:latest fs --exit-code 1 --severity CRITICAL,HIGH --no-progress /src
                        """,
                        """
                        docker run --rm -v "%WORKSPACE%:/src" -w /src python:3.13-slim sh -c "pip install --no-cache-dir -q bandit && bandit -c .bandit -r backend/app -f json -o bandit-report.json && bandit -c .bandit -r backend/app" && ^
                        docker run --rm -v "%WORKSPACE%:/src" semgrep/semgrep:latest semgrep --config p/python --config p/javascript --error --json --output /src/semgrep-report.json /src/backend/app /src/frontend && ^
                        docker run --rm -v "%WORKSPACE%:/src" aquasec/trivy:latest fs --exit-code 1 --severity CRITICAL,HIGH --no-progress /src
                        """
                    )
                }
            }
            post {
                always {
                    archiveArtifacts artifacts: 'bandit-report.json,semgrep-report.json', allowEmptyArchive: true
                }
            }
        }

        // Task 7: Automate Zero-Downtime Deployment with Jenkins
        stage('Deploy to System') {
            steps {
                script {
                    echo "Deploying FreshMart v${APP_VERSION} to ${params.APP_ENV} via ${params.DEPLOY_TARGET}..."
                    if (params.DEPLOY_TARGET == 'docker-compose') {
                        runPlatformCmd(
                            "docker compose up -d --build",
                            "docker compose up -d --build"
                        )
                    } else if (params.DEPLOY_TARGET == 'kubernetes') {
                        runPlatformCmd(
                            """
                            minikube image load ${BACKEND_IMAGE}:${APP_VERSION} || true
                            minikube image load ${FRONTEND_IMAGE}:${APP_VERSION} || true
                            kubectl apply -f k8s/
                            kubectl set image deployment/freshmart-backend backend=${BACKEND_IMAGE}:${APP_VERSION} -n ${K8S_NAMESPACE}
                            kubectl set image deployment/freshmart-frontend frontend=${FRONTEND_IMAGE}:${APP_VERSION} -n ${K8S_NAMESPACE}
                            kubectl rollout status deployment/freshmart-backend -n ${K8S_NAMESPACE} --timeout=120s
                            kubectl rollout status deployment/freshmart-frontend -n ${K8S_NAMESPACE} --timeout=120s
                            """,
                            """
                            minikube image load %BACKEND_IMAGE%:%APP_VERSION% && ^
                            minikube image load %FRONTEND_IMAGE%:%APP_VERSION% && ^
                            kubectl apply -f k8s/ && ^
                            kubectl set image deployment/freshmart-backend backend=%BACKEND_IMAGE%:%APP_VERSION% -n %K8S_NAMESPACE% && ^
                            kubectl set image deployment/freshmart-frontend frontend=%FRONTEND_IMAGE%:%APP_VERSION% -n %K8S_NAMESPACE% && ^
                            kubectl rollout status deployment/freshmart-backend -n %K8S_NAMESPACE% --timeout=120s && ^
                            kubectl rollout status deployment/freshmart-frontend -n %K8S_NAMESPACE% --timeout=120s
                            """
                        )
                    } else if (params.DEPLOY_TARGET == 'helm') {
                        runPlatformCmd(
                            """
                            minikube image load ${BACKEND_IMAGE}:${APP_VERSION} || true
                            minikube image load ${FRONTEND_IMAGE}:${APP_VERSION} || true
                            helm upgrade --install freshmart ./helm/freshmart \
                                --namespace ${K8S_NAMESPACE} \
                                --create-namespace \
                                --set backend.image.tag=${APP_VERSION} \
                                --set frontend.image.tag=${APP_VERSION} \
                                --set backend.env.APP_ENV=${params.APP_ENV} \
                                --atomic --wait --timeout 180s
                            """,
                            """
                            minikube image load %BACKEND_IMAGE%:%APP_VERSION% && ^
                            minikube image load %FRONTEND_IMAGE%:%APP_VERSION% && ^
                            helm upgrade --install freshmart ./helm/freshmart --namespace %K8S_NAMESPACE% --create-namespace --set backend.image.tag=%APP_VERSION% --set frontend.image.tag=%APP_VERSION% --set backend.env.APP_ENV=%APP_ENV% --atomic --wait --timeout 180s
                            """
                        )
                    }
                }
            }
        }

        stage('Post-Deploy Smoke Test') {
            steps {
                echo "Verifying deployed FreshMart endpoints..."
                script {
                    if (params.DEPLOY_TARGET == 'docker-compose') {
                        def smokeCmd = "python -c \"import time, urllib.request; [time.sleep(2) for _ in range(15) if not (__import__('urllib.request').request.urlopen('http://localhost:8088/ready').status == 200)]; print(urllib.request.urlopen('http://localhost:8088/ready').read().decode())\""
                        runPlatformCmd(
                            """
                            for i in \$(seq 1 15); do
                                if curl -fsS http://localhost:${FRONTEND_PORT}/ready; then
                                    curl -fsS http://localhost:${FRONTEND_PORT}/health
                                    exit 0
                                fi
                                sleep 2
                            done
                            exit 1
                            """,
                            """
                            python -c "import time, urllib.request; ok=False; [((ok:=True) if urllib.request.urlopen('http://127.0.0.1:8088/ready', timeout=3).status==200 else None) if not ok else None for _ in range(15) if not ok and (time.sleep(2) or True)]"
                            """
                        )
                    } else {
                        runPlatformCmd(
                            "kubectl get pods -n ${K8S_NAMESPACE}",
                            "kubectl get pods -n %K8S_NAMESPACE%"
                        )
                    }
                }
            }
        }
    }

    post {
        success {
            echo "FreshMart pipeline succeeded for build ${APP_VERSION}."
        }
        failure {
            echo "FreshMart pipeline failed! Check test or SAST reports."
        }
    }
}
