#ifndef __STM_EXECUTE_H__
#define __STM_EXECUTE_H__

#include <unistd.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
	FILE* fd;
	pid_t pid;
} STM_PFD;

typedef enum {
	CMDEXE_WAIT = 0,
	CMDEXE_NO_WAIT
} STM_CMDEXE_WAIT;

int stm_system( const char* filepath, char *const argv[], int arg_num, STM_CMDEXE_WAIT bWait);
int stm_popen( STM_PFD* pfd, const char* filepath, const char* type, char *const argv[] , int argc);
int stm_pclose( STM_PFD* pfd );

#ifdef __cplusplus
}
#endif

#endif//__STM_EXECUTE_H__
