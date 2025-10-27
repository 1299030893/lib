#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <errno.h>
#include <limits.h>
#include <sys/time.h>
#include <sys/resource.h>

#include "stm_cmdexecute.h"

#ifdef STM_DPRO_PLATFORM
static char* envlist[] = {
	"LD_LIBRARY_PATH=/lib:/devel/lib:/opt/sony/lib:/opt/oss/lib:/opt/oss/directfb/lib:",
	NULL
};
#else
static char** envlist = NULL;
#endif

static int checkarg( const char* filepath, char *const argv[], int argc )
{
	const int maxarg = 20;

	if(filepath == NULL || strlen(filepath) > PATH_MAX || filepath[0] != '/'){
		return -1;
	}

	/* args num check */
	if( argc > maxarg){
		return -1;
	}
	
	/* null terminate check */
	if( argv == NULL){
		return -1;
	}else{
		int i;
		for( i=0; i < argc; i++ ){
			if( argv[i] == NULL) {
				break;
			}
		}
		if(i >= argc)
			return -1;
	}
	return 0 ;
}

static void cleanenv(void)
{
	int fd;
	struct rlimit rlim;
	int maxFd = 256;

	if(getrlimit(RLIMIT_NOFILE, &rlim) == 0) {
	    maxFd = rlim.rlim_cur;
	}

	/* close file descripter. better implementation is "call open or dup with O_CLOEXEC" */
	for (fd=3; fd<maxFd; fd++) (void) close(fd);
}

static int stm_system_work( const char* filepath, char *const argv[], int argc, STM_CMDEXE_WAIT bWait, char** elist)
{
	pid_t pid;
	int status = 0;

	if( checkarg(filepath,argv,argc) < 0 )
		return -1;

	/* Create child process */
	pid = fork();
	if(pid < 0){
		/* failed */
		return -1;
	}else if(pid == 0){
		if(bWait == CMDEXE_WAIT){
			/* child process */
			cleanenv();
			execve(filepath,argv,elist);
			//exit child process at error
			_exit(EXIT_FAILURE);
		}else{
			//disconnect process
			pid_t  c_pid;
			c_pid = fork();
			if(c_pid < 0){
				_exit(EXIT_FAILURE);
			}else if(c_pid == 0){
				/* child process */
				cleanenv();
				execve(filepath,argv,elist);
				//exit child process at error
				_exit(EXIT_FAILURE);
			}else{
				_exit(EXIT_SUCCESS);
			}
		}
	}else{
		int ret;
		do{
			ret = waitpid(pid,&status,0);
		}while( ((ret == -1) && (errno != ECHILD) && (errno != EINTR)) || ((!WIFEXITED(status)) && (!WIFSIGNALED(status))) ); 
	}
	return status;
}

int stm_system_IM( const char* filepath, char *const argv[], int argc, STM_CMDEXE_WAIT bWait)
{
	extern char **environ;
	return stm_system_work( filepath, argv, argc, bWait, environ);
}

int stm_system( const char* filepath, char *const argv[], int argc, STM_CMDEXE_WAIT bWait)
{
	return stm_system_work( filepath, argv, argc, bWait, envlist);
}

static int setup_pipe(const char* type,int* pipefd)
{
	int ret = -1;

	if(type[0] == 'r'){
		/* connect to stdout */
		ret = dup2(pipefd[1],1);
	}else if(type[0] == 'w'){
		/* connect to stdin */
		ret = dup2(pipefd[0],0);
	}
	close(pipefd[0]); /* close read descripter */
	close(pipefd[1]); /* close write descripter */
	
	return ret;
}

int stm_popen( STM_PFD* pfd, const char* filepath, const char* type, char *const argv[], int argc)
{
	FILE *file;
	pid_t pid;
	int pipefd[2];

	file = NULL;
	if(pfd == NULL)
		return -1;

	pfd->fd  = NULL;
	pfd->pid = -1;
	
	if( checkarg(filepath,argv,argc) < 0 )
		return -1;
	
	if(type == NULL || (*type != 'r' && *type != 'w')){
		return -1;
	}
	
	/* Create pipe */
	if(pipe(pipefd) < 0)
		return -1;

	/* Create child process */
	pid = fork();
	if(pid < 0){
		/* failed */
		close(pipefd[0]); /* close read descripter */
		close(pipefd[1]); /* close write descripter */
		return -1;
	}else if(pid == 0){
		/* child process */
		if (setup_pipe(type,pipefd) < 0)
			return -1;
		cleanenv();
		execve(filepath,argv,envlist);

		//exit child process at error
		_exit(EXIT_FAILURE);
	}else{
		/* current process */
		if(type[0] == 'r'){
			file = fdopen(pipefd[0],"r");
			close(pipefd[1]); /* close write descripter */
		}else if(type[0] == 'w'){
			close(pipefd[0]); /* close read descripter */
			file = fdopen(pipefd[1],"w");
		}

		pfd->fd   = file;
		pfd->pid  = pid;
	}
	return 0;
}

int stm_pclose( STM_PFD* pfd )
{
	int status;
	pid_t ret;

	status = 0;
	if(pfd->fd != NULL){
		fflush(pfd->fd);
		fclose(pfd->fd);
		pfd->fd = NULL;
	}

	if( pfd->pid > 0 ){
		do{
			ret = waitpid(pfd->pid,&status,0);
		}while( ((ret == -1) && (errno != ECHILD) && (errno != EINTR)) || ((!WIFEXITED(status)) && (!WIFSIGNALED(status))) ); 
		if(ret != -1) pfd->pid = -1;
	}

	return status;
}

